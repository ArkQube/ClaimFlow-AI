"""
ClaimFlow AI — Unit Tests
===========================
Tests for all agents using demo/mock mode (no API keys needed).
"""

import pytest
import asyncio
import os

# Force demo mode
os.environ["DEMO_MODE"] = "true"

from agents.fraud_detection.agent import FraudDetectionAgent
from agents.compliance.agent import ComplianceCheckAgent
from agents.triage.agent import TriageAgent
from agents.communication.agent import CommunicationAgent
from agents.models import (
    RiskLevel,
    RecommendedAction,
    ClaimType,
    Severity,
    CommunicationType,
)


# ── Fraud Detection Agent Tests ──────────────────────────────

class TestFraudDetectionAgent:
    """Tests for the LangChain-based fraud detection agent."""

    @pytest.fixture(autouse=True)
    def setup(self):
        self.agent = FraudDetectionAgent(demo_mode=True)

    @pytest.mark.asyncio
    async def test_low_risk_claim(self, simple_auto_claim):
        """Low-value claim with clean history should be LOW risk."""
        result = await self.agent.analyze(simple_auto_claim)
        assert result.claim_id == "TEST-001"
        assert result.risk_score < 40
        assert result.risk_level == RiskLevel.LOW
        assert result.recommended_action == RecommendedAction.AUTO_PROCESS
        assert len(result.reasoning) > 0

    @pytest.mark.asyncio
    async def test_high_risk_claim(self, suspicious_claim):
        """High-value claim with history and suspicious keywords should be HIGH risk."""
        result = await self.agent.analyze(suspicious_claim)
        assert result.claim_id == "TEST-002"
        assert result.risk_score >= 50
        assert result.risk_level in (RiskLevel.MEDIUM, RiskLevel.HIGH)
        assert result.recommended_action in (
            RecommendedAction.ADJUSTER_REVIEW,
            RecommendedAction.INVESTIGATE,
        )
        assert len(result.key_indicators) > 0

    @pytest.mark.asyncio
    async def test_risk_score_bounds(self, simple_auto_claim):
        """Risk score should always be between 0 and 100."""
        result = await self.agent.analyze(simple_auto_claim)
        assert 0 <= result.risk_score <= 100

    @pytest.mark.asyncio
    async def test_analyzed_at_timestamp(self, simple_auto_claim):
        """Result should have an analysis timestamp."""
        result = await self.agent.analyze(simple_auto_claim)
        assert result.analyzed_at is not None


# ── Compliance Check Agent Tests ─────────────────────────────

class TestComplianceCheckAgent:
    """Tests for the regulatory compliance agent."""

    @pytest.fixture(autouse=True)
    def setup(self):
        self.agent = ComplianceCheckAgent(demo_mode=True)

    @pytest.mark.asyncio
    async def test_compliant_claim(self, home_damage_claim):
        """Fully documented claim with valid policy should be compliant."""
        result = await self.agent.check(home_damage_claim)
        assert result.claim_id == "TEST-004"
        assert result.is_compliant is True
        assert len(result.violations) == 0

    @pytest.mark.asyncio
    async def test_incomplete_documents(self, health_claim_incomplete):
        """Claim with missing documents should have violations."""
        result = await self.agent.check(health_claim_incomplete)
        assert result.claim_id == "TEST-003"
        assert result.is_compliant is False
        assert any("DOCUMENTATION" in v.rule for v in result.violations)

    @pytest.mark.asyncio
    async def test_coverage_limit_exceeded(self, suspicious_claim):
        """Claim near/above coverage limit should generate warnings."""
        result = await self.agent.check(suspicious_claim)
        # Amount is $95k against $100k limit — should warn
        has_coverage_issue = (
            any("COVERAGE" in v.rule for v in result.violations)
            or any("coverage" in w.lower() for w in result.warnings)
        )
        assert has_coverage_issue

    @pytest.mark.asyncio
    async def test_checked_at_timestamp(self, simple_auto_claim):
        """Result should have a check timestamp."""
        result = await self.agent.check(simple_auto_claim)
        assert result.checked_at is not None


# ── Triage Agent Tests ───────────────────────────────────────

class TestTriageAgent:
    """Tests for the triage and classification agent."""

    @pytest.fixture(autouse=True)
    def setup(self):
        self.agent = TriageAgent(demo_mode=True)

    @pytest.mark.asyncio
    async def test_auto_claim_classification(self, simple_auto_claim):
        """Auto claim with car keywords should classify as AUTO."""
        result = await self.agent.classify(simple_auto_claim)
        assert result.claim_id == "TEST-001"
        assert result.claim_type == ClaimType.AUTO
        assert result.severity == Severity.LOW
        assert result.priority >= 1
        assert result.routing == "auto_process"

    @pytest.mark.asyncio
    async def test_health_claim_classification(self, health_claim_incomplete):
        """Health claim with medical keywords should classify as HEALTH."""
        result = await self.agent.classify(health_claim_incomplete)
        assert result.claim_type == ClaimType.HEALTH

    @pytest.mark.asyncio
    async def test_home_claim_classification(self, home_damage_claim):
        """Home claim with property keywords should classify as HOME."""
        result = await self.agent.classify(home_damage_claim)
        assert result.claim_type == ClaimType.HOME

    @pytest.mark.asyncio
    async def test_travel_claim_classification(self, travel_claim):
        """Travel claim with flight keywords should classify as TRAVEL."""
        result = await self.agent.classify(travel_claim)
        assert result.claim_type == ClaimType.TRAVEL

    @pytest.mark.asyncio
    async def test_high_value_severity(self, suspicious_claim):
        """Very high value claim should get HIGH or CRITICAL severity."""
        result = await self.agent.classify(suspicious_claim)
        assert result.severity in (Severity.HIGH, Severity.CRITICAL)
        assert result.priority >= 7

    @pytest.mark.asyncio
    async def test_priority_range(self, simple_auto_claim):
        """Priority should be between 1 and 10."""
        result = await self.agent.classify(simple_auto_claim)
        assert 1 <= result.priority <= 10

    @pytest.mark.asyncio
    async def test_reasoning_provided(self, simple_auto_claim):
        """Triage should always provide reasoning."""
        result = await self.agent.classify(simple_auto_claim)
        assert len(result.reasoning) > 0


# ── Communication Agent Tests ────────────────────────────────

class TestCommunicationAgent:
    """Tests for the CrewAI-based communication agent."""

    @pytest.fixture(autouse=True)
    def setup(self):
        self.agent = CommunicationAgent(demo_mode=True)

    @pytest.mark.asyncio
    async def test_acknowledgment(self, simple_auto_claim):
        """Should generate a proper acknowledgment email."""
        result = await self.agent.generate(
            simple_auto_claim, CommunicationType.ACKNOWLEDGMENT
        )
        assert result.claim_id == "TEST-001"
        assert "TEST-001" in result.subject
        assert "John Smith" in result.body
        assert result.tone_check is not None

    @pytest.mark.asyncio
    async def test_settlement_offer(self, simple_auto_claim):
        """Should generate a settlement offer with correct amount."""
        result = await self.agent.generate(
            simple_auto_claim,
            CommunicationType.SETTLEMENT_OFFER,
            context={"settlement_amount": 1350.00},
        )
        assert "1,350.00" in result.body
        assert result.compliance_check is not None

    @pytest.mark.asyncio
    async def test_denial_notice(self, suspicious_claim):
        """Should generate a denial notice with reason."""
        result = await self.agent.generate(
            suspicious_claim,
            CommunicationType.DENIAL_NOTICE,
            context={"denial_reason": "Fraudulent claim detected"},
        )
        assert "denied" in result.subject.lower() or "decision" in result.subject.lower()
        assert "appeal" in result.body.lower()

    @pytest.mark.asyncio
    async def test_document_request(self, health_claim_incomplete):
        """Should generate a document request."""
        result = await self.agent.generate(
            health_claim_incomplete,
            CommunicationType.DOCUMENT_REQUEST,
            context={"missing_documents": "- Medical records\n- Itemized bill"},
        )
        assert "document" in result.subject.lower() or "required" in result.subject.lower()

    @pytest.mark.asyncio
    async def test_all_communication_types(self, simple_auto_claim):
        """All communication types should generate without errors."""
        for comm_type in CommunicationType:
            result = await self.agent.generate(simple_auto_claim, comm_type)
            assert result.subject is not None
            assert result.body is not None
            assert len(result.body) > 50


# ── Orchestrator Integration Tests ───────────────────────────

class TestOrchestrator:
    """Integration tests for the claims orchestrator."""

    @pytest.fixture(autouse=True)
    def setup(self):
        from orchestrator import ClaimsOrchestrator
        self.orchestrator = ClaimsOrchestrator()

    @pytest.mark.asyncio
    async def test_submit_claim(self, simple_auto_claim):
        """Submitting a claim should create a case."""
        case = await self.orchestrator.submit_claim(simple_auto_claim)
        assert case.claim_id == "TEST-001"
        assert case.current_stage.value == "INTAKE"
        assert len(case.communications) == 1  # Acknowledgment sent

    @pytest.mark.asyncio
    async def test_process_low_risk_claim(self, simple_auto_claim):
        """Low-risk claim should process through to settlement/payment."""
        case = await self.orchestrator.submit_claim(simple_auto_claim)
        case = await self.orchestrator.process_claim("TEST-001")
        # Should get to SETTLEMENT, PAYMENT, or CLOSED (or pause at ADJUSTER_REVIEW for amount)
        assert case.triage_result is not None
        assert case.fraud_assessment is not None
        assert case.compliance_result is not None

    @pytest.mark.asyncio
    async def test_process_suspicious_claim(self, suspicious_claim):
        """Suspicious claim should pause for human review."""
        case = await self.orchestrator.submit_claim(suspicious_claim)
        case = await self.orchestrator.process_claim("TEST-002")
        assert case.requires_human_review is True
        assert case.current_stage.value in ("FRAUD_REVIEW", "ADJUSTER_REVIEW")

    @pytest.mark.asyncio
    async def test_human_approval_flow(self, suspicious_claim):
        """Human approval should continue processing past fraud review."""
        await self.orchestrator.submit_claim(suspicious_claim)
        await self.orchestrator.process_claim("TEST-002")
        case = await self.orchestrator.approve_human_review(
            "TEST-002", "APPROVE", "Test Reviewer", "Cleared after review"
        )
        assert len(case.human_decisions) == 1
        # High-value settlement ($79.9k) exceeds auto-approve limit ($5k),
        # so case moves to ADJUSTER_REVIEW for a second human gate
        assert case.current_stage.value in ("ADJUSTER_REVIEW", "SETTLEMENT", "PAYMENT", "CLOSED")

    @pytest.mark.asyncio
    async def test_human_denial_flow(self, suspicious_claim):
        """Human denial should move to DENIED stage."""
        await self.orchestrator.submit_claim(suspicious_claim)
        await self.orchestrator.process_claim("TEST-002")
        case = await self.orchestrator.approve_human_review(
            "TEST-002", "DENY", "Investigator", "Fraud confirmed"
        )
        assert case.current_stage.value == "DENIED"

    @pytest.mark.asyncio
    async def test_audit_trail(self, simple_auto_claim):
        """All processing steps should be logged in the audit trail."""
        await self.orchestrator.submit_claim(simple_auto_claim)
        case = await self.orchestrator.process_claim("TEST-001")
        assert len(case.audit_trail) >= 3  # At minimum: created, intake, triage

    @pytest.mark.asyncio
    async def test_case_serialization(self, simple_auto_claim):
        """Case should serialize to dictionary properly."""
        case = await self.orchestrator.submit_claim(simple_auto_claim)
        data = case.to_dict()
        assert "claim_id" in data
        assert "current_stage" in data
        assert "audit_trail" in data
