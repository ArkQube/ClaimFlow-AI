"""
ClaimFlow AI — Agent Package
=============================
Multi-agent insurance claims processing system.

Agents:
    - FraudDetectionAgent: LangChain-based fraud analysis
    - ComplianceCheckAgent: Regulatory compliance validation
    - TriageAgent: Claim classification and routing
    - CommunicationAgent: CrewAI-based customer communications
"""

from agents.fraud_detection.agent import FraudDetectionAgent
from agents.compliance.agent import ComplianceCheckAgent
from agents.triage.agent import TriageAgent
from agents.communication.agent import CommunicationAgent

__all__ = [
    "FraudDetectionAgent",
    "ComplianceCheckAgent",
    "TriageAgent",
    "CommunicationAgent",
]
