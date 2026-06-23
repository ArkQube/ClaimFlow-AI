"""
ClaimFlow AI — Compliance Check Agent
=======================================
Regulatory compliance validation engine for insurance claims.
Designed to work with the UiPath Python SDK patterns.

Validates claims against:
- Policy validity dates
- Coverage limits
- Required documentation completeness
- Jurisdictional regulatory rules
- Waiting period compliance
"""

import logging
from datetime import datetime, date
from typing import Optional

from agents.models import (
    ClaimData,
    ComplianceResult,
    ComplianceViolation,
)
from agents.config import get_config

logger = logging.getLogger(__name__)


# Jurisdictional rules database (simplified for demo)
JURISDICTIONAL_RULES = {
    "US-CA": {
        "name": "California",
        "max_filing_days": 365,
        "min_notification_hours": 24,
        "requires_police_report": ["AUTO", "HOME"],
        "anti_fraud_statement_required": True,
    },
    "US-NY": {
        "name": "New York",
        "max_filing_days": 180,
        "min_notification_hours": 48,
        "requires_police_report": ["AUTO"],
        "anti_fraud_statement_required": True,
    },
    "US-TX": {
        "name": "Texas",
        "max_filing_days": 730,
        "min_notification_hours": 24,
        "requires_police_report": ["AUTO", "HOME"],
        "anti_fraud_statement_required": False,
    },
    "US-FL": {
        "name": "Florida",
        "max_filing_days": 365,
        "min_notification_hours": 24,
        "requires_police_report": ["AUTO"],
        "anti_fraud_statement_required": True,
    },
    "DEFAULT": {
        "name": "Default",
        "max_filing_days": 365,
        "min_notification_hours": 24,
        "requires_police_report": ["AUTO"],
        "anti_fraud_statement_required": False,
    },
}

# Required documents by claim type
REQUIRED_DOCUMENTS = {
    "AUTO": [
        "claim_form",
        "drivers_license",
        "vehicle_registration",
        "incident_report",
        "damage_photos",
    ],
    "HOME": [
        "claim_form",
        "property_deed",
        "incident_report",
        "damage_photos",
        "repair_estimate",
    ],
    "HEALTH": [
        "claim_form",
        "medical_records",
        "itemized_bill",
        "referral_letter",
    ],
    "LIFE": [
        "claim_form",
        "death_certificate",
        "beneficiary_identification",
        "policy_document",
    ],
    "TRAVEL": [
        "claim_form",
        "travel_itinerary",
        "receipts",
        "incident_report",
    ],
}


class ComplianceCheckAgent:
    """
    Regulatory compliance validation agent for insurance claims.

    Performs comprehensive rule-based checks against policy terms,
    jurisdictional regulations, documentation requirements, and
    waiting period compliance.

    Designed to integrate with UiPath Coded Agents via Python SDK.
    """

    def __init__(self, demo_mode: Optional[bool] = None):
        """
        Initialize the Compliance Check Agent.

        Args:
            demo_mode: Override demo mode setting. If None, uses config.
        """
        self.config = get_config()
        self.demo_mode = demo_mode if demo_mode is not None else self.config.demo_mode
        logger.info(
            "ComplianceCheckAgent initialized (demo_mode=%s)", self.demo_mode
        )

    async def check(self, claim: ClaimData) -> ComplianceResult:
        """
        Run all compliance checks against a claim.

        Args:
            claim: The claim data to validate.

        Returns:
            ComplianceResult with violations, warnings, and required actions.
        """
        logger.info("Starting compliance check for claim %s", claim.claim_id)
        start_time = datetime.now()

        violations = []
        warnings = []
        required_actions = []

        # Run all compliance checks
        self._check_policy_validity(claim, violations, warnings)
        self._check_coverage_limits(claim, violations, warnings)
        self._check_documentation_completeness(claim, violations, warnings, required_actions)
        self._check_jurisdictional_rules(claim, violations, warnings, required_actions)
        self._check_waiting_period(claim, violations, warnings)
        self._check_duplicate_claims(claim, violations, warnings)

        is_compliant = len(violations) == 0

        elapsed = (datetime.now() - start_time).total_seconds()
        logger.info(
            "Compliance check completed for claim %s: compliant=%s, "
            "violations=%d, warnings=%d (%.2fs)",
            claim.claim_id,
            is_compliant,
            len(violations),
            len(warnings),
            elapsed,
        )

        return ComplianceResult(
            claim_id=claim.claim_id,
            is_compliant=is_compliant,
            violations=violations,
            warnings=warnings,
            required_actions=required_actions,
            checked_at=datetime.now(),
        )

    def _check_policy_validity(
        self,
        claim: ClaimData,
        violations: list[ComplianceViolation],
        warnings: list[str],
    ) -> None:
        """Check if the policy was active at the time of the incident."""
        logger.debug("Checking policy validity for claim %s", claim.claim_id)

        if not claim.policy_start_date or not claim.policy_end_date:
            warnings.append(
                "Policy dates not provided — unable to verify policy validity"
            )
            return

        try:
            policy_start = self._parse_date(claim.policy_start_date)
            policy_end = self._parse_date(claim.policy_end_date)
            incident = self._parse_date(claim.incident_date)

            if incident < policy_start:
                violations.append(
                    ComplianceViolation(
                        rule="POLICY_VALIDITY",
                        severity="CRITICAL",
                        description=(
                            f"Incident date ({incident}) is before policy start date ({policy_start}). "
                            "Policy was not active at the time of the incident."
                        ),
                    )
                )
            elif incident > policy_end:
                violations.append(
                    ComplianceViolation(
                        rule="POLICY_VALIDITY",
                        severity="CRITICAL",
                        description=(
                            f"Incident date ({incident}) is after policy end date ({policy_end}). "
                            "Policy had expired at the time of the incident."
                        ),
                    )
                )
            else:
                logger.debug("Policy was active at time of incident")

        except (ValueError, TypeError) as e:
            warnings.append(f"Could not parse policy/incident dates: {e}")

    def _check_coverage_limits(
        self,
        claim: ClaimData,
        violations: list[ComplianceViolation],
        warnings: list[str],
    ) -> None:
        """Check if the claim amount is within coverage limits."""
        logger.debug("Checking coverage limits for claim %s", claim.claim_id)

        if not claim.coverage_limit or claim.coverage_limit <= 0:
            warnings.append(
                "Coverage limit not specified — unable to verify claim amount against limit"
            )
            return

        if claim.amount > claim.coverage_limit:
            violations.append(
                ComplianceViolation(
                    rule="COVERAGE_LIMIT",
                    severity="HIGH",
                    description=(
                        f"Claim amount (${claim.amount:,.2f}) exceeds coverage limit "
                        f"(${claim.coverage_limit:,.2f}) by ${claim.amount - claim.coverage_limit:,.2f}"
                    ),
                )
            )
        elif claim.amount > claim.coverage_limit * 0.9:
            warnings.append(
                f"Claim amount (${claim.amount:,.2f}) is within 10% of coverage limit "
                f"(${claim.coverage_limit:,.2f}) — may require additional review"
            )

    def _check_documentation_completeness(
        self,
        claim: ClaimData,
        violations: list[ComplianceViolation],
        warnings: list[str],
        required_actions: list[str],
    ) -> None:
        """Check if all required documents have been submitted."""
        logger.debug("Checking documentation for claim %s", claim.claim_id)

        claim_type = claim.claim_type.value if hasattr(claim.claim_type, 'value') else str(claim.claim_type)
        required_docs = REQUIRED_DOCUMENTS.get(claim_type, REQUIRED_DOCUMENTS.get("AUTO", []))

        submitted_docs = []
        if claim.documents:
            submitted_docs = [doc.doc_type.lower() for doc in claim.documents]

        missing_docs = [
            doc for doc in required_docs if doc.lower() not in submitted_docs
        ]

        if missing_docs:
            violations.append(
                ComplianceViolation(
                    rule="DOCUMENTATION_COMPLETENESS",
                    severity="MEDIUM",
                    description=(
                        f"Missing required documents for {claim_type} claim: "
                        f"{', '.join(missing_docs)}"
                    ),
                )
            )
            required_actions.append(
                f"Request missing documents from claimant: {', '.join(missing_docs)}"
            )

    def _check_jurisdictional_rules(
        self,
        claim: ClaimData,
        violations: list[ComplianceViolation],
        warnings: list[str],
        required_actions: list[str],
    ) -> None:
        """Check jurisdiction-specific regulatory requirements."""
        logger.debug("Checking jurisdictional rules for claim %s", claim.claim_id)

        jurisdiction = getattr(claim, 'jurisdiction', None) or "DEFAULT"
        rules = JURISDICTIONAL_RULES.get(jurisdiction, JURISDICTIONAL_RULES["DEFAULT"])

        # Check filing deadline
        if claim.incident_date and claim.filed_date:
            try:
                incident = self._parse_date(claim.incident_date)
                filed = self._parse_date(claim.filed_date)
                days_to_file = (filed - incident).days

                if days_to_file > rules["max_filing_days"]:
                    violations.append(
                        ComplianceViolation(
                            rule="FILING_DEADLINE",
                            severity="CRITICAL",
                            description=(
                                f"Claim filed {days_to_file} days after incident. "
                                f"{rules['name']} requires filing within {rules['max_filing_days']} days."
                            ),
                        )
                    )
            except (ValueError, TypeError):
                pass

        # Check police report requirement
        claim_type = claim.claim_type.value if hasattr(claim.claim_type, 'value') else str(claim.claim_type)
        if claim_type in rules.get("requires_police_report", []):
            submitted_docs = []
            if claim.documents:
                submitted_docs = [doc.doc_type.lower() for doc in claim.documents]
            if "police_report" not in submitted_docs and "incident_report" not in submitted_docs:
                warnings.append(
                    f"{rules['name']} recommends a police/incident report for {claim_type} claims"
                )

        # Check anti-fraud statement
        if rules.get("anti_fraud_statement_required", False):
            required_actions.append(
                f"Ensure anti-fraud statement is signed (required in {rules['name']})"
            )

    def _check_waiting_period(
        self,
        claim: ClaimData,
        violations: list[ComplianceViolation],
        warnings: list[str],
    ) -> None:
        """Check if the claim respects the policy waiting period."""
        logger.debug("Checking waiting period for claim %s", claim.claim_id)

        waiting_period_days = getattr(claim, 'waiting_period_days', None) or 0

        if waiting_period_days > 0 and claim.policy_start_date and claim.incident_date:
            try:
                policy_start = self._parse_date(claim.policy_start_date)
                incident = self._parse_date(claim.incident_date)
                days_since_start = (incident - policy_start).days

                if days_since_start < waiting_period_days:
                    violations.append(
                        ComplianceViolation(
                            rule="WAITING_PERIOD",
                            severity="HIGH",
                            description=(
                                f"Incident occurred {days_since_start} days after policy start. "
                                f"Waiting period of {waiting_period_days} days has not been met."
                            ),
                        )
                    )
            except (ValueError, TypeError):
                pass

    def _check_duplicate_claims(
        self,
        claim: ClaimData,
        violations: list[ComplianceViolation],
        warnings: list[str],
    ) -> None:
        """Check for potential duplicate claims."""
        logger.debug("Checking for duplicate claims for %s", claim.claim_id)

        if claim.claim_history:
            for historical in claim.claim_history:
                # Check for same incident date and similar amount
                if (
                    hasattr(historical, 'date')
                    and str(historical.date) == str(claim.incident_date)
                    and hasattr(historical, 'amount')
                    and abs(historical.amount - claim.amount) < claim.amount * 0.1
                ):
                    violations.append(
                        ComplianceViolation(
                            rule="DUPLICATE_CLAIM",
                            severity="CRITICAL",
                            description=(
                                f"Potential duplicate: Claim {historical.claim_id} filed on same "
                                f"incident date with similar amount (${historical.amount:,.2f} vs ${claim.amount:,.2f})"
                            ),
                        )
                    )
                    break

    @staticmethod
    def _parse_date(value) -> date:
        """Parse a date value from string or date object."""
        if isinstance(value, date):
            return value
        if isinstance(value, datetime):
            return value.date()
        if isinstance(value, str):
            return date.fromisoformat(value)
        raise ValueError(f"Cannot parse date from {type(value)}: {value}")
