"""
ClaimFlow AI — Triage & Classification Agent
==============================================
Classifies insurance claims by type, severity, and priority.
Determines initial routing for the Maestro Case workflow.

Uses a hybrid rule-based + keyword analysis approach for
reliable, explainable classification.
"""

import logging
from datetime import datetime
from typing import Optional

from agents.models import (
    ClaimData,
    TriageResult,
    ClaimType,
    Severity,
)
from agents.config import get_config

logger = logging.getLogger(__name__)


# Keyword mappings for claim type classification
CLAIM_TYPE_KEYWORDS = {
    ClaimType.AUTO: [
        "car", "vehicle", "auto", "accident", "collision", "driver",
        "traffic", "fender", "bumper", "windshield", "tire", "engine",
        "motorcycle", "truck", "parking", "hit and run", "dui",
        "rear-ended", "sideswiped", "totaled",
    ],
    ClaimType.HOME: [
        "house", "home", "property", "roof", "flood", "fire", "burglary",
        "plumbing", "water damage", "foundation", "storm", "hail",
        "vandalism", "theft", "broken window", "electrical",
        "pipe burst", "mold", "termite",
    ],
    ClaimType.HEALTH: [
        "medical", "hospital", "surgery", "doctor", "prescription",
        "diagnosis", "treatment", "injury", "illness", "emergency",
        "dental", "vision", "therapy", "rehabilitation", "lab test",
        "x-ray", "mri", "ambulance",
    ],
    ClaimType.LIFE: [
        "death", "deceased", "beneficiary", "life insurance", "funeral",
        "mortality", "passed away", "accidental death", "terminal",
        "life policy",
    ],
    ClaimType.TRAVEL: [
        "travel", "flight", "luggage", "cancellation", "delay",
        "trip", "hotel", "booking", "passport", "abroad",
        "international", "airline", "cruise", "vacation",
    ],
}

# Amount thresholds for severity by claim type
SEVERITY_THRESHOLDS = {
    ClaimType.AUTO: {"LOW": 2000, "MEDIUM": 10000, "HIGH": 50000},
    ClaimType.HOME: {"LOW": 5000, "MEDIUM": 25000, "HIGH": 100000},
    ClaimType.HEALTH: {"LOW": 1000, "MEDIUM": 10000, "HIGH": 50000},
    ClaimType.LIFE: {"LOW": 25000, "MEDIUM": 100000, "HIGH": 500000},
    ClaimType.TRAVEL: {"LOW": 500, "MEDIUM": 2500, "HIGH": 10000},
}


class TriageAgent:
    """
    Triage and classification agent for insurance claims.

    Classifies claims by type (AUTO, HOME, HEALTH, LIFE, TRAVEL),
    assigns severity (LOW, MEDIUM, HIGH, CRITICAL), calculates
    priority score (1-10), and determines routing.

    Uses a hybrid approach combining rule-based keyword matching
    with configurable thresholds for reliable, explainable results.
    """

    def __init__(self, demo_mode: Optional[bool] = None):
        """
        Initialize the Triage Agent.

        Args:
            demo_mode: Override demo mode setting. If None, uses config.
        """
        self.config = get_config()
        self.demo_mode = demo_mode if demo_mode is not None else self.config.demo_mode
        logger.info("TriageAgent initialized (demo_mode=%s)", self.demo_mode)

    async def classify(self, claim: ClaimData) -> TriageResult:
        """
        Classify and triage an insurance claim.

        Args:
            claim: The claim data to classify.

        Returns:
            TriageResult with claim_type, severity, priority, routing, and reasoning.
        """
        logger.info("Starting triage for claim %s", claim.claim_id)
        start_time = datetime.now()
        reasoning = []

        # Step 1: Classify claim type
        claim_type = self._classify_type(claim, reasoning)

        # Step 2: Assess severity
        severity = self._assess_severity(claim, claim_type, reasoning)

        # Step 3: Calculate priority score (1-10)
        priority = self._calculate_priority(claim, claim_type, severity, reasoning)

        # Step 4: Determine routing
        routing = self._determine_routing(severity, priority, reasoning)

        elapsed = (datetime.now() - start_time).total_seconds()
        logger.info(
            "Triage completed for claim %s: type=%s, severity=%s, priority=%d, routing=%s (%.2fs)",
            claim.claim_id,
            claim_type.value,
            severity.value,
            priority,
            routing,
            elapsed,
        )

        return TriageResult(
            claim_id=claim.claim_id,
            claim_type=claim_type,
            severity=severity,
            priority=priority,
            routing=routing,
            reasoning=reasoning,
            classified_at=datetime.now(),
        )

    def _classify_type(self, claim: ClaimData, reasoning: list[str]) -> ClaimType:
        """Classify the claim type using keyword analysis."""
        # If claim already has a type set, use it
        if claim.claim_type and claim.claim_type != ClaimType.AUTO:
            reasoning.append(
                f"Claim type pre-set to {claim.claim_type.value}"
            )
            return claim.claim_type

        description = claim.description.lower()
        scores: dict[ClaimType, int] = {}

        for claim_type, keywords in CLAIM_TYPE_KEYWORDS.items():
            score = sum(1 for kw in keywords if kw in description)
            if score > 0:
                scores[claim_type] = score

        if scores:
            best_type = max(scores, key=scores.get)
            best_score = scores[best_type]
            reasoning.append(
                f"Classified as {best_type.value} based on {best_score} keyword matches "
                f"in claim description"
            )
            if len(scores) > 1:
                alternatives = [
                    f"{t.value}({s})" for t, s in sorted(
                        scores.items(), key=lambda x: x[1], reverse=True
                    )
                    if t != best_type
                ]
                reasoning.append(
                    f"Alternative classifications considered: {', '.join(alternatives)}"
                )
            return best_type

        # Default to AUTO if no keywords matched
        reasoning.append(
            "No strong keyword matches found — defaulting to AUTO classification"
        )
        return ClaimType.AUTO

    def _assess_severity(
        self,
        claim: ClaimData,
        claim_type: ClaimType,
        reasoning: list[str],
    ) -> Severity:
        """Assess claim severity based on amount and type-specific thresholds."""
        thresholds = SEVERITY_THRESHOLDS.get(
            claim_type, SEVERITY_THRESHOLDS[ClaimType.AUTO]
        )

        if claim.amount >= thresholds["HIGH"]:
            severity = Severity.CRITICAL
            reasoning.append(
                f"CRITICAL severity: Amount ${claim.amount:,.2f} exceeds high threshold "
                f"${thresholds['HIGH']:,.2f} for {claim_type.value} claims"
            )
        elif claim.amount >= thresholds["MEDIUM"]:
            severity = Severity.HIGH
            reasoning.append(
                f"HIGH severity: Amount ${claim.amount:,.2f} exceeds medium threshold "
                f"${thresholds['MEDIUM']:,.2f} for {claim_type.value} claims"
            )
        elif claim.amount >= thresholds["LOW"]:
            severity = Severity.MEDIUM
            reasoning.append(
                f"MEDIUM severity: Amount ${claim.amount:,.2f} exceeds low threshold "
                f"${thresholds['LOW']:,.2f} for {claim_type.value} claims"
            )
        else:
            severity = Severity.LOW
            reasoning.append(
                f"LOW severity: Amount ${claim.amount:,.2f} is below low threshold "
                f"${thresholds['LOW']:,.2f} for {claim_type.value} claims"
            )

        return severity

    def _calculate_priority(
        self,
        claim: ClaimData,
        claim_type: ClaimType,
        severity: Severity,
        reasoning: list[str],
    ) -> int:
        """Calculate priority score from 1 (lowest) to 10 (highest)."""
        # Base priority from severity
        severity_scores = {
            Severity.LOW: 2,
            Severity.MEDIUM: 4,
            Severity.HIGH: 7,
            Severity.CRITICAL: 9,
        }
        priority = severity_scores.get(severity, 5)

        # Boost for claim history (frequent claimant = slightly higher priority)
        if claim.claim_history and len(claim.claim_history) >= 2:
            priority = min(10, priority + 1)
            reasoning.append(
                f"Priority boosted by 1 due to {len(claim.claim_history)} previous claims"
            )

        # Boost for life insurance claims (inherently high priority)
        if claim_type == ClaimType.LIFE:
            priority = max(priority, 8)
            reasoning.append("Life insurance claims receive minimum priority of 8")

        # Boost for very high amounts regardless of type
        if claim.amount > 100000:
            priority = min(10, priority + 1)
            reasoning.append(
                f"Priority boosted for high-value claim (${claim.amount:,.2f})"
            )

        reasoning.append(f"Final priority score: {priority}/10")
        return priority

    def _determine_routing(
        self,
        severity: Severity,
        priority: int,
        reasoning: list[str],
    ) -> str:
        """Determine the routing path for the claim."""
        if priority >= 9:
            routing = "immediate_attention"
            reasoning.append(
                "Routing: IMMEDIATE ATTENTION — high priority requires expedited handling"
            )
        elif priority >= 7:
            routing = "priority_review"
            reasoning.append(
                "Routing: PRIORITY REVIEW — elevated priority for senior adjuster"
            )
        elif severity in (Severity.MEDIUM, Severity.HIGH):
            routing = "standard_review"
            reasoning.append(
                "Routing: STANDARD REVIEW — standard processing with adjuster review"
            )
        else:
            routing = "auto_process"
            reasoning.append(
                "Routing: AUTO PROCESS — low-risk claim eligible for automated processing"
            )

        return routing
