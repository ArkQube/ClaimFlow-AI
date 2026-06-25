"""
ClaimFlow AI — Fraud Detection Agent
======================================
LangChain-based agent using GPT-4o for intelligent fraud pattern analysis.

Analyzes insurance claims for fraud indicators including:
- Duplicate claim patterns
- Unusual claim amounts vs. policy limits
- Frequency of claims from same claimant
- Inconsistencies between description and evidence
- Geographic anomalies
"""

import logging
import json
import hashlib
from datetime import datetime
from typing import Optional

from agents.models import (
    ClaimData,
    FraudAssessment,
    RiskLevel,
    RecommendedAction,
)
from agents.config import get_config

logger = logging.getLogger(__name__)


FRAUD_ANALYSIS_PROMPT = """You are an expert insurance fraud investigator AI agent. Analyze the following insurance claim for potential fraud indicators.

## Claim Details
- **Claim ID**: {claim_id}
- **Claimant**: {claimant_name}
- **Claim Type**: {claim_type}
- **Amount Requested**: ${amount:,.2f}
- **Date of Incident**: {incident_date}
- **Date Filed**: {filed_date}
- **Description**: {description}
- **Policy Number**: {policy_number}
- **Coverage Limit**: ${coverage_limit:,.2f}

## Claim History
- **Previous Claims Count**: {previous_claims_count}
- **Previous Claims Total**: ${previous_claims_total:,.2f}
- **Previous Claims Details**: {claim_history}

## Analysis Required
Evaluate the following fraud indicators and provide a risk assessment:

1. **Duplicate Patterns**: Is this claim similar to previous claims from the same claimant?
2. **Amount Anomalies**: Is the claimed amount unusually high relative to the incident and policy limits?
3. **Frequency Analysis**: Has the claimant filed an unusual number of claims recently?
4. **Description Inconsistencies**: Are there red flags in the incident description?
5. **Timing Patterns**: Is the timing of the claim suspicious (e.g., shortly after policy purchase)?
6. **Geographic Anomalies**: Any location-based red flags?

## Response Format
Respond with a JSON object:
{{
    "risk_score": <integer 0-100>,
    "risk_level": "<LOW|MEDIUM|HIGH>",
    "reasoning": ["<factor 1>", "<factor 2>", ...],
    "recommended_action": "<AUTO_PROCESS|ADJUSTER_REVIEW|INVESTIGATE>",
    "key_indicators": ["<indicator 1>", "<indicator 2>", ...]
}}
"""


class FraudDetectionAgent:
    """
    LangChain-based fraud detection agent that analyzes insurance claims
    for potential fraud indicators using GPT-4o.

    Supports both live LLM analysis and a mock/demo mode that works
    without API keys for demonstration purposes.
    """

    def __init__(self, demo_mode: Optional[bool] = None):
        """
        Initialize the Fraud Detection Agent.

        Args:
            demo_mode: Override demo mode setting. If None, uses config.
        """
        self.config = get_config()
        self.demo_mode = demo_mode if demo_mode is not None else self.config.demo_mode
        self._chain = None

        if not self.demo_mode:
            self._initialize_chain()

        logger.info(
            "FraudDetectionAgent initialized (demo_mode=%s)", self.demo_mode
        )

    def _initialize_chain(self) -> None:
        """Initialize the LangChain chain with Groq (free) or OpenAI."""
        try:
            from langchain_core.prompts import ChatPromptTemplate
            from langchain_core.output_parsers import JsonOutputParser

            llm = None

            # Try Groq first (free tier)
            groq_key = self.config.groq_api_key
            if groq_key:
                try:
                    from langchain_groq import ChatGroq
                    llm = ChatGroq(
                        model="llama-3.3-70b-versatile",
                        temperature=0.1,
                        api_key=groq_key,
                    )
                    logger.info("Using Groq (llama-3.3-70b-versatile) — FREE tier")
                except ImportError:
                    # Groq package not installed, try OpenAI-compatible endpoint
                    from langchain_openai import ChatOpenAI
                    llm = ChatOpenAI(
                        model="llama-3.3-70b-versatile",
                        temperature=0.1,
                        api_key=groq_key,
                        base_url="https://api.groq.com/openai/v1",
                    )
                    logger.info("Using Groq via OpenAI-compatible endpoint — FREE tier")

            # Fall back to OpenAI if no Groq key
            if llm is None and self.config.openai_api_key:
                from langchain_openai import ChatOpenAI
                llm = ChatOpenAI(
                    model=self.config.openai_model,
                    temperature=0.1,
                    api_key=self.config.openai_api_key,
                )
                logger.info("Using OpenAI (%s)", self.config.openai_model)

            if llm is None:
                logger.warning("No LLM API key found, falling back to demo mode")
                self.demo_mode = True
                return

            prompt = ChatPromptTemplate.from_template(FRAUD_ANALYSIS_PROMPT)
            parser = JsonOutputParser()
            self._chain = prompt | llm | parser

            logger.info("LangChain chain initialized successfully")
        except ImportError as e:
            logger.warning(
                "LangChain dependencies not available, falling back to demo mode: %s", e
            )
            self.demo_mode = True
        except Exception as e:
            logger.error("Failed to initialize LangChain chain: %s", e)
            self.demo_mode = True

    async def analyze(self, claim: ClaimData) -> FraudAssessment:
        """
        Analyze a claim for fraud indicators.

        Args:
            claim: The claim data to analyze.

        Returns:
            FraudAssessment with risk score, level, reasoning, and recommended action.
        """
        logger.info("Starting fraud analysis for claim %s", claim.claim_id)
        start_time = datetime.now()

        try:
            if self.demo_mode:
                result = self._mock_analysis(claim)
            else:
                result = await self._llm_analysis(claim)

            elapsed = (datetime.now() - start_time).total_seconds()
            logger.info(
                "Fraud analysis completed for claim %s: risk_score=%d, risk_level=%s (%.2fs)",
                claim.claim_id,
                result.risk_score,
                result.risk_level.value,
                elapsed,
            )
            return result

        except Exception as e:
            logger.error(
                "Fraud analysis failed for claim %s: %s", claim.claim_id, e
            )
            # Return a safe default — flag for human review
            return FraudAssessment(
                claim_id=claim.claim_id,
                risk_score=50,
                risk_level=RiskLevel.MEDIUM,
                reasoning=[f"Analysis error: {str(e)}", "Defaulting to manual review"],
                recommended_action=RecommendedAction.ADJUSTER_REVIEW,
                key_indicators=["system_error"],
                analyzed_at=datetime.now(),
            )

    async def _llm_analysis(self, claim: ClaimData) -> FraudAssessment:
        """Run LLM-based fraud analysis using LangChain."""
        previous_claims_count = len(claim.claim_history) if claim.claim_history else 0
        previous_claims_total = (
            sum(h.amount for h in claim.claim_history) if claim.claim_history else 0.0
        )
        claim_history_str = ""
        if claim.claim_history:
            claim_history_str = "; ".join(
                f"Claim {h.claim_id}: ${h.amount:,.2f} ({h.claim_type}) on {h.date}"
                for h in claim.claim_history
            )
        else:
            claim_history_str = "No previous claims on record"

        input_data = {
            "claim_id": claim.claim_id,
            "claimant_name": claim.claimant_name,
            "claim_type": claim.claim_type.value if hasattr(claim.claim_type, 'value') else str(claim.claim_type),
            "amount": claim.amount,
            "incident_date": str(claim.incident_date),
            "filed_date": str(claim.filed_date),
            "description": claim.description,
            "policy_number": claim.policy_number or "N/A",
            "coverage_limit": claim.coverage_limit or 0.0,
            "previous_claims_count": previous_claims_count,
            "previous_claims_total": previous_claims_total,
            "claim_history": claim_history_str,
        }

        result = await self._chain.ainvoke(input_data)

        return FraudAssessment(
            claim_id=claim.claim_id,
            risk_score=int(result.get("risk_score", 50)),
            risk_level=RiskLevel(result.get("risk_level", "MEDIUM")),
            reasoning=result.get("reasoning", []),
            recommended_action=RecommendedAction(
                result.get("recommended_action", "ADJUSTER_REVIEW")
            ),
            key_indicators=result.get("key_indicators", []),
            analyzed_at=datetime.now(),
        )

    def _mock_analysis(self, claim: ClaimData) -> FraudAssessment:
        """
        Mock fraud analysis for demo mode.
        Uses deterministic heuristics to produce realistic-looking results.
        """
        risk_score = 10  # Base score
        reasoning = []
        indicators = []

        # Factor 1: Claim amount relative to coverage
        if claim.coverage_limit and claim.coverage_limit > 0:
            amount_ratio = claim.amount / claim.coverage_limit
            if amount_ratio > 0.9:
                risk_score += 25
                reasoning.append(
                    f"Claim amount (${claim.amount:,.2f}) is {amount_ratio:.0%} of coverage limit — unusually high"
                )
                indicators.append("high_amount_ratio")
            elif amount_ratio > 0.7:
                risk_score += 10
                reasoning.append(
                    f"Claim amount is {amount_ratio:.0%} of coverage limit — moderately high"
                )

        # Factor 2: High absolute amount
        if claim.amount > 50000:
            risk_score += 20
            reasoning.append(
                f"High-value claim (${claim.amount:,.2f}) requires additional scrutiny"
            )
            indicators.append("high_value")
        elif claim.amount > 20000:
            risk_score += 10
            reasoning.append(
                f"Significant claim value (${claim.amount:,.2f})"
            )

        # Factor 3: Claim frequency
        if claim.claim_history:
            history_count = len(claim.claim_history)
            if history_count >= 3:
                risk_score += 20
                reasoning.append(
                    f"Claimant has {history_count} previous claims — frequent claimant pattern"
                )
                indicators.append("frequent_claimant")
            elif history_count >= 2:
                risk_score += 10
                reasoning.append(
                    f"Claimant has {history_count} previous claims"
                )

        # Factor 4: Description analysis (keyword-based in mock)
        suspicious_keywords = [
            "total loss", "stolen", "fire", "mysterious", "unknown",
            "no witnesses", "cash", "disappeared", "untraceable"
        ]
        description_lower = claim.description.lower()
        found_keywords = [kw for kw in suspicious_keywords if kw in description_lower]
        if found_keywords:
            risk_score += 15
            reasoning.append(
                f"Description contains suspicious keywords: {', '.join(found_keywords)}"
            )
            indicators.append("suspicious_description")

        # Factor 5: Filing delay
        if claim.incident_date and claim.filed_date:
            try:
                from datetime import date
                if isinstance(claim.incident_date, str):
                    incident = date.fromisoformat(claim.incident_date)
                else:
                    incident = claim.incident_date
                if isinstance(claim.filed_date, str):
                    filed = date.fromisoformat(claim.filed_date)
                else:
                    filed = claim.filed_date
                delay_days = (filed - incident).days
                if delay_days > 30:
                    risk_score += 10
                    reasoning.append(
                        f"Claim filed {delay_days} days after incident — delayed reporting"
                    )
                    indicators.append("delayed_filing")
            except (ValueError, TypeError):
                pass

        # Ensure score is within bounds
        risk_score = max(0, min(100, risk_score))

        # Add positive indicator if low risk
        if risk_score < 30:
            reasoning.append("No significant fraud indicators detected")
            reasoning.append("Claim appears consistent with typical filing patterns")

        # Determine risk level and action
        if risk_score >= self.config.fraud_threshold_high:
            risk_level = RiskLevel.HIGH
            action = RecommendedAction.INVESTIGATE
        elif risk_score >= self.config.fraud_threshold_medium:
            risk_level = RiskLevel.MEDIUM
            action = RecommendedAction.ADJUSTER_REVIEW
        else:
            risk_level = RiskLevel.LOW
            action = RecommendedAction.AUTO_PROCESS

        return FraudAssessment(
            claim_id=claim.claim_id,
            risk_score=risk_score,
            risk_level=risk_level,
            reasoning=reasoning,
            recommended_action=action,
            key_indicators=indicators if indicators else ["none_detected"],
            analyzed_at=datetime.now(),
        )
