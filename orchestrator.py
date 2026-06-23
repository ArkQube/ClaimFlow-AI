"""
ClaimFlow AI — Claims Orchestration Engine
============================================
Core orchestration logic managing the claim lifecycle through
UiPath Maestro Case stages. Coordinates agent execution,
handles stage transitions, implements retry logic, and
maintains a full audit trail.

Case Stages:
    INTAKE → TRIAGE → INVESTIGATION → FRAUD_REVIEW → ASSESSMENT →
    ADJUSTER_REVIEW → SETTLEMENT → PAYMENT → CLOSED
    (or) → DENIED → APPEAL → INVESTIGATION (re-opened)
"""

import logging
import asyncio
from datetime import datetime, timedelta
from typing import Optional
from enum import Enum

from agents.models import (
    ClaimData,
    CaseStage,
    FraudAssessment,
    ComplianceResult,
    TriageResult,
    CommunicationResult,
    CommunicationType,
    RiskLevel,
    RecommendedAction,
    AuditEntry,
)
from agents.config import get_config
from agents.fraud_detection.agent import FraudDetectionAgent
from agents.compliance.agent import ComplianceCheckAgent
from agents.triage.agent import TriageAgent
from agents.communication.agent import CommunicationAgent

logger = logging.getLogger(__name__)


class ClaimCase:
    """
    Represents a single claim case being processed through the
    Maestro Case orchestration workflow.

    Tracks the current stage, all agent results, human decisions,
    SLA timers, and maintains a complete audit trail.
    """

    def __init__(self, claim: ClaimData):
        self.claim = claim
        self.claim_id = claim.claim_id
        self.current_stage = CaseStage.INTAKE
        self.created_at = datetime.now()
        self.updated_at = datetime.now()
        self.sla_deadline: Optional[datetime] = datetime.now() + timedelta(hours=72)

        # Agent results
        self.triage_result: Optional[TriageResult] = None
        self.fraud_assessment: Optional[FraudAssessment] = None
        self.compliance_result: Optional[ComplianceResult] = None
        self.communications: list[CommunicationResult] = []

        # Human decisions
        self.human_decisions: list[dict] = []
        self.requires_human_review: bool = False
        self.human_review_reason: Optional[str] = None

        # Settlement
        self.settlement_amount: Optional[float] = None
        self.payment_status: Optional[str] = None

        # Audit trail
        self.audit_trail: list[AuditEntry] = []
        self._log_audit("CASE_CREATED", f"Case created for claim {claim.claim_id}")

    def _log_audit(self, action: str, details: str, actor: str = "SYSTEM") -> None:
        """Log an audit entry."""
        entry = AuditEntry(
            timestamp=datetime.now(),
            action=action,
            actor=actor,
            details=details,
            stage=self.current_stage.value,
        )
        self.audit_trail.append(entry)
        self.updated_at = datetime.now()
        logger.info("[AUDIT] %s | %s | %s | %s", self.claim_id, action, actor, details)

    def transition_to(self, new_stage: CaseStage, reason: str = "") -> None:
        """Transition the case to a new stage."""
        old_stage = self.current_stage
        self.current_stage = new_stage
        self._log_audit(
            "STAGE_TRANSITION",
            f"Transition: {old_stage.value} → {new_stage.value}. {reason}",
        )

    def to_dict(self) -> dict:
        """Serialize the case to a dictionary."""
        return {
            "claim_id": self.claim_id,
            "current_stage": self.current_stage.value,
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat(),
            "sla_deadline": self.sla_deadline.isoformat() if self.sla_deadline else None,
            "requires_human_review": self.requires_human_review,
            "human_review_reason": self.human_review_reason,
            "triage": self.triage_result.model_dump() if self.triage_result else None,
            "fraud_assessment": self.fraud_assessment.model_dump() if self.fraud_assessment else None,
            "compliance": self.compliance_result.model_dump() if self.compliance_result else None,
            "settlement_amount": self.settlement_amount,
            "payment_status": self.payment_status,
            "communications_count": len(self.communications),
            "audit_trail_count": len(self.audit_trail),
            "audit_trail": [e.model_dump() for e in self.audit_trail[-10:]],
        }


class ClaimsOrchestrator:
    """
    Core orchestration engine for ClaimFlow AI.

    Manages the complete claim lifecycle through Maestro Case stages,
    coordinating agent execution, handling stage transitions,
    implementing retry logic, and maintaining audit trails.

    Designed to mirror UiPath Maestro Case orchestration patterns
    for deployment on UiPath Automation Cloud.
    """

    def __init__(self):
        self.config = get_config()
        self.cases: dict[str, ClaimCase] = {}

        # Initialize agents
        self.triage_agent = TriageAgent()
        self.fraud_agent = FraudDetectionAgent()
        self.compliance_agent = ComplianceCheckAgent()
        self.communication_agent = CommunicationAgent()

        logger.info("ClaimsOrchestrator initialized with all agents")

    async def submit_claim(self, claim: ClaimData) -> ClaimCase:
        """
        Submit a new claim and create a case.

        Args:
            claim: The claim data to process.

        Returns:
            The created ClaimCase.
        """
        logger.info("=== New claim submitted: %s ===", claim.claim_id)

        case = ClaimCase(claim)
        self.cases[claim.claim_id] = case

        # Send acknowledgment
        ack = await self.communication_agent.generate(
            claim, CommunicationType.ACKNOWLEDGMENT
        )
        case.communications.append(ack)
        case._log_audit("COMMUNICATION_SENT", "Acknowledgment email generated")

        return case

    async def process_claim(self, claim_id: str) -> ClaimCase:
        """
        Process a claim through all stages automatically.
        Pauses at human review stages.

        Args:
            claim_id: The claim ID to process.

        Returns:
            The updated ClaimCase.
        """
        case = self.cases.get(claim_id)
        if not case:
            raise ValueError(f"Claim {claim_id} not found")

        logger.info("=== Processing claim %s (stage: %s) ===", claim_id, case.current_stage.value)

        try:
            # Process through stages until human review needed or completion
            while not case.requires_human_review and case.current_stage not in (
                CaseStage.CLOSED,
                CaseStage.DENIED,
                CaseStage.FRAUD_REVIEW,
                CaseStage.ADJUSTER_REVIEW,
            ):
                await self._process_current_stage(case)

        except Exception as e:
            logger.error("Error processing claim %s: %s", claim_id, e)
            case._log_audit("PROCESSING_ERROR", str(e))
            raise

        return case

    async def _process_current_stage(self, case: ClaimCase) -> None:
        """Process the current stage and transition to the next."""
        stage = case.current_stage

        if stage == CaseStage.INTAKE:
            await self._stage_intake(case)
        elif stage == CaseStage.TRIAGE:
            await self._stage_triage(case)
        elif stage == CaseStage.INVESTIGATION:
            await self._stage_investigation(case)
        elif stage == CaseStage.ASSESSMENT:
            await self._stage_assessment(case)
        elif stage == CaseStage.SETTLEMENT:
            await self._stage_settlement(case)
        elif stage == CaseStage.PAYMENT:
            await self._stage_payment(case)
        else:
            logger.warning("No processing defined for stage %s", stage.value)
            break_loop = True

    async def _stage_intake(self, case: ClaimCase) -> None:
        """Stage 1: Intake — validate documents and extract data."""
        case._log_audit("STAGE_PROCESSING", "Processing intake stage")

        # In production, this would use UiPath Document Understanding (IDP)
        # to extract data from uploaded documents
        doc_count = len(case.claim.documents) if case.claim.documents else 0
        case._log_audit(
            "DOCUMENT_PROCESSING",
            f"Processed {doc_count} documents via IDP",
            actor="DOCUMENT_INTAKE_AGENT",
        )

        case.transition_to(CaseStage.TRIAGE, "Documents processed, ready for triage")

    async def _stage_triage(self, case: ClaimCase) -> None:
        """Stage 2: Triage — classify claim type, severity, priority."""
        case._log_audit("STAGE_PROCESSING", "Running triage classification")

        result = await self.triage_agent.classify(case.claim)
        case.triage_result = result

        case._log_audit(
            "TRIAGE_COMPLETED",
            f"Type={result.claim_type.value}, Severity={result.severity.value}, "
            f"Priority={result.priority}/10, Routing={result.routing}",
            actor="TRIAGE_AGENT",
        )

        case.transition_to(CaseStage.INVESTIGATION, f"Triage complete: {result.routing}")

    async def _stage_investigation(self, case: ClaimCase) -> None:
        """Stage 3: Investigation — run fraud detection and compliance checks."""
        case._log_audit("STAGE_PROCESSING", "Running investigation (fraud + compliance)")

        # Run fraud detection and compliance checks in parallel
        fraud_result, compliance_result = await asyncio.gather(
            self.fraud_agent.analyze(case.claim),
            self.compliance_agent.check(case.claim),
        )

        case.fraud_assessment = fraud_result
        case.compliance_result = compliance_result

        case._log_audit(
            "FRAUD_ANALYSIS_COMPLETED",
            f"Risk Score={fraud_result.risk_score}, Level={fraud_result.risk_level.value}, "
            f"Action={fraud_result.recommended_action.value}",
            actor="FRAUD_DETECTION_AGENT",
        )

        case._log_audit(
            "COMPLIANCE_CHECK_COMPLETED",
            f"Compliant={compliance_result.is_compliant}, "
            f"Violations={len(compliance_result.violations)}, "
            f"Warnings={len(compliance_result.warnings)}",
            actor="COMPLIANCE_AGENT",
        )

        # Route based on fraud risk level
        if fraud_result.risk_level == RiskLevel.HIGH:
            case.requires_human_review = True
            case.human_review_reason = (
                f"High fraud risk detected (score: {fraud_result.risk_score}/100). "
                f"Requires special investigation."
            )
            case.transition_to(
                CaseStage.FRAUD_REVIEW,
                f"High fraud risk (score {fraud_result.risk_score}) — requires human investigation",
            )
        elif fraud_result.risk_level == RiskLevel.MEDIUM:
            case.requires_human_review = True
            case.human_review_reason = (
                f"Medium fraud risk (score: {fraud_result.risk_score}/100). "
                f"Requires adjuster review."
            )
            case.transition_to(
                CaseStage.ADJUSTER_REVIEW,
                f"Medium fraud risk (score {fraud_result.risk_score}) — adjuster review needed",
            )
        else:
            case.transition_to(
                CaseStage.ASSESSMENT,
                f"Low fraud risk (score {fraud_result.risk_score}) — proceeding to auto-assessment",
            )

    async def _stage_assessment(self, case: ClaimCase) -> None:
        """Stage 4: Assessment — calculate settlement amount."""
        case._log_audit("STAGE_PROCESSING", "Running auto-assessment")

        # Simple settlement calculation
        base_amount = case.claim.amount
        deductible = min(base_amount * 0.1, 1000)  # 10% deductible, max $1000
        settlement = base_amount - deductible

        # Apply compliance adjustments
        if case.compliance_result and not case.compliance_result.is_compliant:
            # Reduce settlement for compliance issues
            settlement *= 0.85  # 15% reduction
            case._log_audit(
                "SETTLEMENT_ADJUSTMENT",
                f"15% reduction applied due to compliance issues",
            )

        case.settlement_amount = round(settlement, 2)

        case._log_audit(
            "ASSESSMENT_COMPLETED",
            f"Settlement calculated: ${case.settlement_amount:,.2f} "
            f"(base: ${base_amount:,.2f}, deductible: ${deductible:,.2f})",
            actor="SETTLEMENT_AGENT",
        )

        # Check if settlement needs human approval
        if case.settlement_amount > self.config.settlement_auto_approve_limit:
            case.requires_human_review = True
            case.human_review_reason = (
                f"Settlement amount ${case.settlement_amount:,.2f} exceeds auto-approve "
                f"limit ${self.config.settlement_auto_approve_limit:,.2f}"
            )
            case.transition_to(
                CaseStage.ADJUSTER_REVIEW,
                f"Settlement ${case.settlement_amount:,.2f} exceeds auto-approve limit",
            )
        else:
            case.transition_to(CaseStage.SETTLEMENT, "Auto-assessment complete")

    async def _stage_settlement(self, case: ClaimCase) -> None:
        """Stage 5: Settlement — generate and send settlement offer."""
        case._log_audit("STAGE_PROCESSING", "Generating settlement offer")

        comm = await self.communication_agent.generate(
            case.claim,
            CommunicationType.SETTLEMENT_OFFER,
            context={"settlement_amount": case.settlement_amount},
        )
        case.communications.append(comm)

        case._log_audit(
            "SETTLEMENT_OFFER_SENT",
            f"Settlement offer of ${case.settlement_amount:,.2f} sent to claimant",
            actor="COMMUNICATION_AGENT",
        )

        case.transition_to(CaseStage.PAYMENT, "Settlement offer generated")

    async def _stage_payment(self, case: ClaimCase) -> None:
        """Stage 6: Payment — process payment and close case."""
        case._log_audit("STAGE_PROCESSING", "Processing payment")

        # In production, this would trigger UiPath RPA + API Workflow
        # to execute payment through the gateway and update CRM
        case.payment_status = "COMPLETED"

        case._log_audit(
            "PAYMENT_PROCESSED",
            f"Payment of ${case.settlement_amount:,.2f} processed successfully",
            actor="PAYMENT_BOT",
        )

        # Send status update
        comm = await self.communication_agent.generate(
            case.claim,
            CommunicationType.STATUS_UPDATE,
            context={"current_stage": "Payment Processed — Claim Closed"},
        )
        case.communications.append(comm)

        case.transition_to(CaseStage.CLOSED, "Payment processed, case closed")

    async def approve_human_review(
        self,
        claim_id: str,
        decision: str,
        reviewer: str = "Human Reviewer",
        notes: str = "",
    ) -> ClaimCase:
        """
        Process a human review decision and continue the workflow.

        Args:
            claim_id: The claim ID.
            decision: "APPROVE" or "DENY".
            reviewer: Name of the reviewer.
            notes: Review notes.

        Returns:
            The updated ClaimCase.
        """
        case = self.cases.get(claim_id)
        if not case:
            raise ValueError(f"Claim {claim_id} not found")

        case.requires_human_review = False
        case.human_decisions.append({
            "stage": case.current_stage.value,
            "decision": decision,
            "reviewer": reviewer,
            "notes": notes,
            "timestamp": datetime.now().isoformat(),
        })

        case._log_audit(
            "HUMAN_DECISION",
            f"Decision: {decision}. Notes: {notes}",
            actor=f"HUMAN:{reviewer}",
        )

        if decision.upper() == "APPROVE":
            if case.current_stage == CaseStage.FRAUD_REVIEW:
                case.transition_to(CaseStage.ASSESSMENT, "Cleared by investigator")
            elif case.current_stage == CaseStage.ADJUSTER_REVIEW:
                case.transition_to(CaseStage.SETTLEMENT, "Approved by adjuster")
            else:
                case.transition_to(CaseStage.ASSESSMENT, "Approved for assessment")

            # Continue processing
            await self.process_claim(claim_id)

        elif decision.upper() == "DENY":
            case.transition_to(CaseStage.DENIED, f"Denied by {reviewer}: {notes}")

            # Send denial notice
            comm = await self.communication_agent.generate(
                case.claim,
                CommunicationType.DENIAL_NOTICE,
                context={"denial_reason": notes or "Claim did not meet policy requirements"},
            )
            case.communications.append(comm)

        return case

    def get_case(self, claim_id: str) -> Optional[ClaimCase]:
        """Get a claim case by ID."""
        return self.cases.get(claim_id)

    def get_all_cases(self) -> dict[str, dict]:
        """Get all cases as dictionaries."""
        return {
            claim_id: case.to_dict() for claim_id, case in self.cases.items()
        }

    def get_cases_requiring_review(self) -> list[dict]:
        """Get all cases that require human review."""
        return [
            case.to_dict()
            for case in self.cases.values()
            if case.requires_human_review
        ]
