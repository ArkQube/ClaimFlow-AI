"""
ClaimFlow AI — UiPath Coded Agent Entry Point
================================================
This is the main entry point for the UiPath Python SDK.
Deploy via: uipath pack → uipath publish

Exposes the ClaimFlow orchestration pipeline as a UiPath
Coded Agent that runs within Automation Cloud.
"""

import asyncio
import json
import logging
import os
import sys
from datetime import datetime
from typing import Optional

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from agents.models import (
    ClaimData,
    ClaimDocument,
    ClaimHistory,
    ClaimType,
)
from orchestrator import ClaimsOrchestrator

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(name)-30s | %(levelname)-7s | %(message)s",
)
logger = logging.getLogger("claimflow.uipath_entry")


async def process_claim_async(
    claim_id: str,
    claimant_name: str,
    claim_type: str = "AUTO",
    amount: float = 0.0,
    description: str = "",
    incident_date: str = "",
    filed_date: str = "",
    policy_number: str = "",
    coverage_limit: float = 50000.0,
    documents_json: str = "[]",
    history_json: str = "[]",
) -> dict:
    """
    Process an insurance claim through the full ClaimFlow AI pipeline.

    This function is the UiPath Coded Agent entry point.
    It is called by UiPath Orchestrator when a case reaches
    the automated processing stages.

    Args:
        claim_id: Unique claim identifier
        claimant_name: Name of the policyholder
        claim_type: AUTO, HOME, HEALTH, LIFE, or TRAVEL
        amount: Claimed amount in USD
        description: Incident description
        incident_date: Date of incident (YYYY-MM-DD)
        filed_date: Date claim was filed (YYYY-MM-DD)
        policy_number: Policy number
        coverage_limit: Maximum coverage amount
        documents_json: JSON array of document objects
        history_json: JSON array of claim history objects

    Returns:
        Dictionary with complete processing results including
        triage, fraud assessment, compliance check, settlement,
        communications, and audit trail.
    """
    logger.info("=" * 60)
    logger.info("🛡️ ClaimFlow AI — UiPath Coded Agent")
    logger.info("Processing claim: %s", claim_id)
    logger.info("=" * 60)

    # Parse documents
    documents = []
    try:
        docs_list = json.loads(documents_json) if documents_json else []
        for doc in docs_list:
            documents.append(ClaimDocument(
                doc_id=doc.get("doc_id", "DOC-001"),
                doc_type=doc.get("doc_type", "claim_form"),
                filename=doc.get("filename", "document.pdf"),
            ))
    except (json.JSONDecodeError, TypeError):
        logger.warning("Could not parse documents JSON, using empty list")

    # Parse claim history
    history = []
    try:
        hist_list = json.loads(history_json) if history_json else []
        for h in hist_list:
            history.append(ClaimHistory(
                claim_id=h.get("claim_id", "N/A"),
                claim_type=h.get("claim_type", "AUTO"),
                amount=float(h.get("amount", 0)),
                date=h.get("date", "2024-01-01"),
                status=h.get("status", "closed"),
            ))
    except (json.JSONDecodeError, TypeError):
        logger.warning("Could not parse history JSON, using empty list")

    # Build ClaimData
    claim = ClaimData(
        claim_id=claim_id,
        claimant_name=claimant_name,
        claim_type=ClaimType(claim_type.upper()),
        amount=amount,
        description=description,
        incident_date=incident_date or None,
        filed_date=filed_date or datetime.now().strftime("%Y-%m-%d"),
        policy_number=policy_number or None,
        coverage_limit=coverage_limit,
        documents=documents,
        claim_history=history,
    )

    # Run the orchestration pipeline
    orchestrator = ClaimsOrchestrator()

    # Submit the claim
    case = await orchestrator.submit_claim(claim)
    logger.info("✅ Claim submitted: %s", claim_id)

    # Process through all automated stages
    case = await orchestrator.process_claim(claim_id)
    logger.info("✅ Processing complete: stage=%s", case.current_stage.value)

    # If human review needed, auto-approve in demo mode
    if case.requires_human_review and os.getenv("DEMO_MODE", "true").lower() == "true":
        logger.info("👤 Human review required — auto-approving (demo mode)")
        case = await orchestrator.approve_human_review(
            claim_id,
            decision="APPROVE",
            reviewer="Demo Auto-Reviewer",
            notes="Auto-approved during coded agent execution",
        )

    # Build results
    result = {
        "claim_id": claim_id,
        "status": "SUCCESS",
        "current_stage": case.current_stage.value,
        "requires_human_review": case.requires_human_review,
        "human_review_reason": case.human_review_reason,

        # Triage results
        "triage": {
            "claim_type": case.triage_result.claim_type.value if case.triage_result else None,
            "severity": case.triage_result.severity.value if case.triage_result else None,
            "priority": case.triage_result.priority if case.triage_result else None,
            "routing": case.triage_result.routing if case.triage_result else None,
        },

        # Fraud assessment
        "fraud": {
            "risk_score": case.fraud_assessment.risk_score if case.fraud_assessment else None,
            "risk_level": case.fraud_assessment.risk_level.value if case.fraud_assessment else None,
            "recommended_action": case.fraud_assessment.recommended_action.value if case.fraud_assessment else None,
            "key_indicators": case.fraud_assessment.key_indicators if case.fraud_assessment else [],
        },

        # Compliance
        "compliance": {
            "is_compliant": case.compliance_result.is_compliant if case.compliance_result else None,
            "violations_count": len(case.compliance_result.violations) if case.compliance_result else 0,
            "warnings_count": len(case.compliance_result.warnings) if case.compliance_result else 0,
        },

        # Settlement
        "settlement_amount": case.settlement_amount,
        "payment_status": case.payment_status,

        # Audit
        "audit_entries_count": len(case.audit_trail),
        "communications_count": len(case.communications),
    }

    logger.info("🏁 ClaimFlow AI processing complete for %s", claim_id)
    logger.info("   Stage: %s | Fraud: %s | Compliant: %s | Settlement: $%s",
                result["current_stage"],
                result["fraud"]["risk_level"],
                result["compliance"]["is_compliant"],
                result["settlement_amount"])

    return result


def process_claim(**kwargs) -> dict:
    """Synchronous wrapper for UiPath Coded Agent invocation."""
    return asyncio.run(process_claim_async(**kwargs))


# UiPath Coded Agent entry point
if __name__ == "__main__":
    # Example: process a sample claim
    result = process_claim(
        claim_id="CLM-UIPATH-001",
        claimant_name="John Smith",
        claim_type="AUTO",
        amount=3500.00,
        description="Minor rear-end collision at traffic light. Bumper damage.",
        incident_date="2025-06-01",
        filed_date="2025-06-03",
        coverage_limit=50000.0,
    )
    print(json.dumps(result, indent=2, default=str))
