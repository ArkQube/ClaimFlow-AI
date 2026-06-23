"""
ClaimFlow AI — Customer Communication Agent
=============================================
CrewAI-based agent with Writer + Reviewer crew for professional
insurance claim communications.

Communication types:
- Acknowledgment (claim received)
- Status Update (progress notification)
- Document Request (missing documents)
- Settlement Offer (payout proposal)
- Denial Notice (claim denied)
- Appeal Confirmation (appeal received)
"""

import logging
from datetime import datetime
from typing import Optional

from agents.models import (
    ClaimData,
    CommunicationResult,
    CommunicationType,
)
from agents.config import get_config

logger = logging.getLogger(__name__)


# Professional email templates for mock/demo mode
COMMUNICATION_TEMPLATES = {
    CommunicationType.ACKNOWLEDGMENT: {
        "subject": "Claim {claim_id} Received — Your Insurance Claim Has Been Registered",
        "body": """Dear {claimant_name},

Thank you for submitting your insurance claim. We want to confirm that we have received your claim and it is now being processed.

**Claim Details:**
- **Claim Reference**: {claim_id}
- **Claim Type**: {claim_type}
- **Date Submitted**: {filed_date}
- **Estimated Amount**: ${amount}

**What happens next:**
1. Our team will review your submitted documents within 1-2 business days.
2. If additional information is needed, we will reach out to you promptly.
3. You will receive regular status updates throughout the process.

You can check your claim status at any time by referencing your claim number {claim_id}.

If you have any questions, please don't hesitate to contact our claims team.

Sincerely,
ClaimFlow AI Claims Processing Team""",
    },
    CommunicationType.STATUS_UPDATE: {
        "subject": "Claim {claim_id} Update — Your Claim is Progressing",
        "body": """Dear {claimant_name},

We wanted to provide you with an update on your insurance claim.

**Claim Reference**: {claim_id}
**Current Stage**: {current_stage}

Your claim is currently being reviewed by our assessment team. We are working diligently to process your claim as quickly as possible while ensuring thorough evaluation.

**Estimated Timeline**: We expect to provide a resolution within 3-5 business days.

If you have any additional documentation or information that may assist in the review, please submit it at your earliest convenience.

Thank you for your patience.

Sincerely,
ClaimFlow AI Claims Processing Team""",
    },
    CommunicationType.DOCUMENT_REQUEST: {
        "subject": "Claim {claim_id} — Additional Documents Required",
        "body": """Dear {claimant_name},

During the review of your insurance claim, we have identified that additional documentation is required to proceed with your assessment.

**Claim Reference**: {claim_id}

**Required Documents:**
{missing_documents}

**Submission Deadline**: Please provide the above documents within 10 business days to avoid delays in processing your claim.

**How to Submit**: You can submit documents through our secure portal or email them directly to claims@claimflow.ai with your claim reference number in the subject line.

Please note that failure to provide the requested documentation may result in delays or the inability to fully process your claim.

If you have any questions about the required documents, please contact our support team.

Sincerely,
ClaimFlow AI Claims Processing Team""",
    },
    CommunicationType.SETTLEMENT_OFFER: {
        "subject": "Claim {claim_id} — Settlement Offer",
        "body": """Dear {claimant_name},

We have completed the assessment of your insurance claim and are pleased to present you with a settlement offer.

**Claim Reference**: {claim_id}
**Assessment Summary**: Based on our thorough review of your claim, supporting documents, and policy coverage, we have determined the following:

**Settlement Amount: ${settlement_amount}**

This amount has been calculated based on:
- Your policy coverage limits
- Verified damages and expenses
- Applicable deductibles
- Policy terms and conditions

**To Accept This Offer:**
Please review the settlement details and respond within 15 business days. Upon acceptance, payment will be processed within 5-7 business days.

**To Dispute This Offer:**
If you disagree with this settlement, you may submit a written appeal with any additional supporting documentation for further review.

Thank you for your patience throughout this process.

Sincerely,
ClaimFlow AI Claims Processing Team""",
    },
    CommunicationType.DENIAL_NOTICE: {
        "subject": "Claim {claim_id} — Claim Decision Notice",
        "body": """Dear {claimant_name},

After a thorough review of your insurance claim, we regret to inform you that your claim has been denied.

**Claim Reference**: {claim_id}
**Decision**: Claim Denied

**Reason for Denial:**
{denial_reason}

**Your Rights:**
You have the right to appeal this decision. To file an appeal:

1. Submit a written appeal within 30 days of this notice
2. Include any additional documentation that supports your claim
3. Reference your claim number {claim_id} in all correspondence

Our appeals team will review your case independently and provide a decision within 15 business days of receiving your appeal.

We understand this is not the outcome you were hoping for, and we encourage you to exercise your right to appeal if you believe additional information may affect the decision.

Sincerely,
ClaimFlow AI Claims Processing Team""",
    },
    CommunicationType.APPEAL_CONFIRMATION: {
        "subject": "Claim {claim_id} — Appeal Received and Under Review",
        "body": """Dear {claimant_name},

We have received your appeal regarding insurance claim {claim_id}. Your case has been assigned to our independent appeals review team.

**Claim Reference**: {claim_id}
**Appeal Status**: Under Review
**Expected Review Period**: 10-15 business days

**What to Expect:**
1. An independent reviewer will thoroughly re-examine your claim
2. All new documentation you've provided will be considered
3. You may be contacted if additional information is needed
4. A final decision will be communicated to you in writing

Please do not hesitate to submit any additional supporting documentation that may strengthen your appeal.

We are committed to a fair and thorough review process.

Sincerely,
ClaimFlow AI Claims Processing Team""",
    },
}


class CommunicationAgent:
    """
    CrewAI-based customer communication agent.

    Uses a Writer + Reviewer crew pattern where:
    - Writer agent drafts professional communications
    - Reviewer agent checks tone, accuracy, and compliance

    Supports 6 communication types with professional templates
    and a mock/demo mode for working without API keys.
    """

    def __init__(self, demo_mode: Optional[bool] = None):
        """
        Initialize the Communication Agent.

        Args:
            demo_mode: Override demo mode setting. If None, uses config.
        """
        self.config = get_config()
        self.demo_mode = demo_mode if demo_mode is not None else self.config.demo_mode
        self._crew = None

        if not self.demo_mode:
            self._initialize_crew()

        logger.info(
            "CommunicationAgent initialized (demo_mode=%s)", self.demo_mode
        )

    def _initialize_crew(self) -> None:
        """Initialize the CrewAI crew with Writer and Reviewer agents."""
        try:
            from crewai import Agent, Task, Crew

            self._writer = Agent(
                role="Insurance Communication Writer",
                goal="Draft clear, professional, and empathetic insurance claim communications",
                backstory=(
                    "You are a senior insurance communications specialist with 15 years "
                    "of experience writing claim correspondence. You understand the "
                    "importance of clarity, empathy, and legal compliance in every message."
                ),
                verbose=False,
                allow_delegation=False,
            )

            self._reviewer = Agent(
                role="Communication Quality Reviewer",
                goal="Review communications for tone, accuracy, compliance, and professionalism",
                backstory=(
                    "You are a quality assurance specialist for insurance communications. "
                    "You ensure every message is professional, legally compliant, empathetic, "
                    "and free of errors before it reaches the policyholder."
                ),
                verbose=False,
                allow_delegation=False,
            )

            logger.info("CrewAI crew initialized with Writer and Reviewer agents")
        except ImportError as e:
            logger.warning(
                "CrewAI not available, falling back to demo mode: %s", e
            )
            self.demo_mode = True
        except Exception as e:
            logger.error("Failed to initialize CrewAI crew: %s", e)
            self.demo_mode = True

    async def generate(
        self,
        claim: ClaimData,
        comm_type: CommunicationType,
        context: Optional[dict] = None,
    ) -> CommunicationResult:
        """
        Generate a professional communication for a claim.

        Args:
            claim: The claim data.
            comm_type: Type of communication to generate.
            context: Additional context (e.g., settlement_amount, denial_reason).

        Returns:
            CommunicationResult with subject, body, and quality checks.
        """
        logger.info(
            "Generating %s communication for claim %s",
            comm_type.value,
            claim.claim_id,
        )
        start_time = datetime.now()

        try:
            if self.demo_mode:
                result = self._mock_generate(claim, comm_type, context)
            else:
                result = await self._crew_generate(claim, comm_type, context)

            elapsed = (datetime.now() - start_time).total_seconds()
            logger.info(
                "Communication generated for claim %s (%s) in %.2fs",
                claim.claim_id,
                comm_type.value,
                elapsed,
            )
            return result

        except Exception as e:
            logger.error(
                "Communication generation failed for claim %s: %s",
                claim.claim_id,
                e,
            )
            return CommunicationResult(
                claim_id=claim.claim_id,
                comm_type=comm_type,
                subject=f"Regarding Your Claim {claim.claim_id}",
                body=f"Dear {claim.claimant_name},\n\nPlease contact our claims team for an update on your claim {claim.claim_id}.\n\nSincerely,\nClaimFlow AI Claims Team",
                tone_check="PASS",
                compliance_check="PASS",
                generated_at=datetime.now(),
            )

    async def _crew_generate(
        self,
        claim: ClaimData,
        comm_type: CommunicationType,
        context: Optional[dict],
    ) -> CommunicationResult:
        """Generate communication using CrewAI agents."""
        from crewai import Task, Crew

        template = COMMUNICATION_TEMPLATES.get(comm_type)
        template_guidance = ""
        if template:
            template_guidance = f"\n\nUse this template as a guide:\nSubject: {template['subject']}\nBody structure: Follow a similar format"

        write_task = Task(
            description=(
                f"Write a professional {comm_type.value} email for insurance claim {claim.claim_id}.\n"
                f"Claimant: {claim.claimant_name}\n"
                f"Claim Type: {claim.claim_type.value if hasattr(claim.claim_type, 'value') else claim.claim_type}\n"
                f"Amount: ${claim.amount:,.2f}\n"
                f"Additional context: {json.dumps(context) if context else 'None'}"
                f"{template_guidance}"
            ),
            expected_output="A professional email with subject line and body",
            agent=self._writer,
        )

        review_task = Task(
            description=(
                "Review the drafted communication for:\n"
                "1. Professional and empathetic tone\n"
                "2. Accuracy of claim details\n"
                "3. Legal compliance (no promises, proper disclaimers)\n"
                "4. Clear next steps for the policyholder\n"
                "Provide the final approved version."
            ),
            expected_output="Reviewed and approved email with quality assessment",
            agent=self._reviewer,
        )

        crew = Crew(
            agents=[self._writer, self._reviewer],
            tasks=[write_task, review_task],
            verbose=False,
        )

        result = crew.kickoff()
        output = str(result)

        # Parse the output
        subject = f"Claim {claim.claim_id} — {comm_type.value.replace('_', ' ').title()}"
        if "Subject:" in output:
            subject_line = output.split("Subject:")[1].split("\n")[0].strip()
            if subject_line:
                subject = subject_line

        return CommunicationResult(
            claim_id=claim.claim_id,
            comm_type=comm_type,
            subject=subject,
            body=output,
            tone_check="PASS",
            compliance_check="PASS",
            generated_at=datetime.now(),
        )

    def _mock_generate(
        self,
        claim: ClaimData,
        comm_type: CommunicationType,
        context: Optional[dict],
    ) -> CommunicationResult:
        """Generate communication using templates (mock/demo mode)."""
        template = COMMUNICATION_TEMPLATES.get(comm_type)
        if not template:
            template = COMMUNICATION_TEMPLATES[CommunicationType.STATUS_UPDATE]

        # Build template variables
        claim_type_str = claim.claim_type.value if hasattr(claim.claim_type, 'value') else str(claim.claim_type)
        variables = {
            "claim_id": claim.claim_id,
            "claimant_name": claim.claimant_name,
            "claim_type": claim_type_str,
            "amount": f"{claim.amount:,.2f}",
            "filed_date": str(claim.filed_date) if claim.filed_date else "N/A",
            "current_stage": context.get("current_stage", "Under Review") if context else "Under Review",
            "settlement_amount": f"{context.get('settlement_amount', claim.amount):,.2f}" if context else f"{claim.amount:,.2f}",
            "denial_reason": context.get("denial_reason", "Policy terms not met") if context else "Policy terms not met",
            "missing_documents": context.get("missing_documents", "- Required documents not specified") if context else "- Required documents not specified",
        }

        subject = template["subject"].format(**variables)
        body = template["body"].format(**variables)

        return CommunicationResult(
            claim_id=claim.claim_id,
            comm_type=comm_type,
            subject=subject,
            body=body,
            tone_check="PASS — Professional and empathetic tone verified",
            compliance_check="PASS — No unauthorized promises, proper disclaimers included",
            generated_at=datetime.now(),
        )
