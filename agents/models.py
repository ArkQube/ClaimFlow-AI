"""
ClaimFlow AI — Shared Data Models
==================================

Pydantic models and enumerations shared across all agents in the
ClaimFlow AI insurance-claims orchestration system.

Every agent consumes and produces these canonical types so that
data flows cleanly through the UiPath Maestro Case pipeline.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime
from enum import Enum
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


# ---------------------------------------------------------------------------
# Enumerations
# ---------------------------------------------------------------------------

class ClaimType(str, Enum):
    """Insurance claim categories."""
    AUTO = "AUTO"
    HOME = "HOME"
    HEALTH = "HEALTH"
    LIFE = "LIFE"
    TRAVEL = "TRAVEL"
    UNKNOWN = "UNKNOWN"


class Severity(str, Enum):
    """Claim severity levels — drives SLA and routing."""
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"


class RiskLevel(str, Enum):
    """Fraud-risk classification."""
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"


class CaseStage(str, Enum):
    """Stages in the UiPath Maestro Case lifecycle."""
    INTAKE = "INTAKE"
    TRIAGE = "TRIAGE"
    INVESTIGATION = "INVESTIGATION"
    FRAUD_REVIEW = "FRAUD_REVIEW"
    ASSESSMENT = "ASSESSMENT"
    ADJUSTER_REVIEW = "ADJUSTER_REVIEW"
    SETTLEMENT = "SETTLEMENT"
    PAYMENT = "PAYMENT"
    CLOSED = "CLOSED"
    DENIED = "DENIED"
    APPEAL = "APPEAL"


class RecommendedAction(str, Enum):
    """Post-fraud-check recommended actions."""
    AUTO_PROCESS = "AUTO_PROCESS"
    ADJUSTER_REVIEW = "ADJUSTER_REVIEW"
    INVESTIGATE = "INVESTIGATE"


class CommunicationType(str, Enum):
    """Types of outbound customer communications."""
    ACKNOWLEDGMENT = "ACKNOWLEDGMENT"
    STATUS_UPDATE = "STATUS_UPDATE"
    DOCUMENT_REQUEST = "DOCUMENT_REQUEST"
    SETTLEMENT_OFFER = "SETTLEMENT_OFFER"
    DENIAL_NOTICE = "DENIAL_NOTICE"
    APPEAL_CONFIRMATION = "APPEAL_CONFIRMATION"


# ---------------------------------------------------------------------------
# Claim-related input models
# ---------------------------------------------------------------------------

class ClaimDocument(BaseModel):
    """A document attached to an insurance claim."""

    doc_id: str = Field(default_factory=lambda: str(uuid.uuid4())[:8])
    doc_type: str = Field(
        ...,
        description="E.g. 'claim_form', 'police_report', 'medical_records', 'damage_photos'.",
    )
    filename: str = "document.pdf"
    uploaded_at: datetime = Field(default_factory=datetime.now)
    verified: bool = False


class ClaimHistory(BaseModel):
    """Historical claim record for a claimant — used for pattern analysis."""

    claim_id: str
    claim_type: str = "AUTO"
    amount: float = 0.0
    date: str = "2024-01-01"
    status: str = "closed"


class ClaimData(BaseModel):
    """
    Canonical representation of an insurance claim flowing through the
    ClaimFlow AI pipeline. Every agent receives this model.
    """

    claim_id: str = Field(default_factory=lambda: f"CLM-{uuid.uuid4().hex[:8].upper()}")
    claimant_name: str
    claim_type: ClaimType = ClaimType.UNKNOWN
    amount: float = Field(..., gt=0, description="Claimed amount in USD.")
    description: str = ""
    incident_date: Optional[str] = None
    filed_date: Optional[str] = None
    policy_number: Optional[str] = None
    policy_start_date: Optional[str] = None
    policy_end_date: Optional[str] = None
    coverage_limit: Optional[float] = None
    jurisdiction: Optional[str] = "DEFAULT"
    waiting_period_days: Optional[int] = 0
    documents: List[ClaimDocument] = Field(default_factory=list)
    claim_history: List[ClaimHistory] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Agent result models
# ---------------------------------------------------------------------------

class FraudAssessment(BaseModel):
    """Output of the Fraud Detection Agent."""

    claim_id: str
    risk_score: int = Field(..., ge=0, le=100)
    risk_level: RiskLevel
    reasoning: List[str] = Field(default_factory=list)
    recommended_action: RecommendedAction
    key_indicators: List[str] = Field(default_factory=list)
    analyzed_at: datetime = Field(default_factory=datetime.now)


class ComplianceViolation(BaseModel):
    """A single compliance violation."""

    rule: str
    severity: str = "MEDIUM"
    description: str = ""


class ComplianceResult(BaseModel):
    """Output of the Compliance Check Agent."""

    claim_id: str
    is_compliant: bool
    violations: List[ComplianceViolation] = Field(default_factory=list)
    warnings: List[str] = Field(default_factory=list)
    required_actions: List[str] = Field(default_factory=list)
    checked_at: datetime = Field(default_factory=datetime.now)


class TriageResult(BaseModel):
    """Output of the Triage & Classification Agent."""

    claim_id: str
    claim_type: ClaimType
    severity: Severity
    priority: int = Field(..., ge=1, le=10)
    routing: str = Field(
        ..., description="Target queue, e.g. 'auto_process', 'standard_review'."
    )
    reasoning: List[str] = Field(default_factory=list)
    classified_at: datetime = Field(default_factory=datetime.now)


class CommunicationResult(BaseModel):
    """Output of the Customer Communication Agent."""

    claim_id: str
    comm_type: CommunicationType = CommunicationType.STATUS_UPDATE
    subject: str
    body: str
    tone_check: Optional[str] = None
    compliance_check: Optional[str] = None
    generated_at: datetime = Field(default_factory=datetime.now)


# ---------------------------------------------------------------------------
# Settlement & Payment models
# ---------------------------------------------------------------------------

class SettlementCalculation(BaseModel):
    """Breakdown of a proposed settlement."""

    claim_id: str
    claimed_amount: float
    approved_amount: float
    deductible_applied: float = 0.0
    net_payout: float = 0.0
    calculated_at: datetime = Field(default_factory=datetime.now)


class PaymentResult(BaseModel):
    """Result of a payment-processing step."""

    claim_id: str
    payment_id: str = Field(default_factory=lambda: f"PAY-{uuid.uuid4().hex[:8].upper()}")
    amount: float
    status: str = "pending"
    processed_at: Optional[datetime] = None


# ---------------------------------------------------------------------------
# Audit Trail
# ---------------------------------------------------------------------------

class AuditEntry(BaseModel):
    """A single entry in the case audit trail."""

    timestamp: datetime = Field(default_factory=datetime.now)
    action: str
    actor: str = "SYSTEM"
    details: str = ""
    stage: str = ""
