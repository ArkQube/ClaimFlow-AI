"""
Pytest configuration and fixtures for ClaimFlow AI tests.
"""

import pytest
import os
from datetime import datetime

# Force demo mode for tests
os.environ["DEMO_MODE"] = "true"

from agents.models import (
    ClaimData,
    ClaimDocument,
    ClaimHistory,
    ClaimType,
    CommunicationType,
)


@pytest.fixture
def simple_auto_claim() -> ClaimData:
    """Low-risk auto claim that should auto-process."""
    return ClaimData(
        claim_id="TEST-001",
        claimant_name="John Smith",
        claim_type=ClaimType.AUTO,
        amount=1500.00,
        description="Minor fender bender in parking lot. Small dent on rear bumper.",
        incident_date="2025-06-01",
        filed_date="2025-06-03",
        policy_number="POL-AUTO-12345",
        coverage_limit=50000.00,
        policy_start_date="2024-01-01",
        policy_end_date="2026-12-31",
        jurisdiction="US-CA",
        documents=[
            ClaimDocument(
                doc_id="D001",
                doc_type="claim_form",
                filename="claim_form.pdf",
                uploaded_at=datetime.now(),
            ),
            ClaimDocument(
                doc_id="D002",
                doc_type="damage_photos",
                filename="bumper_damage.jpg",
                uploaded_at=datetime.now(),
            ),
            ClaimDocument(
                doc_id="D003",
                doc_type="incident_report",
                filename="police_report.pdf",
                uploaded_at=datetime.now(),
            ),
        ],
        claim_history=[],
    )


@pytest.fixture
def suspicious_claim() -> ClaimData:
    """High-risk suspicious claim with fraud indicators."""
    return ClaimData(
        claim_id="TEST-002",
        claimant_name="Jane Doe",
        claim_type=ClaimType.AUTO,
        amount=95000.00,
        description="Total loss vehicle fire. Car was stolen and found burned. No witnesses.",
        incident_date="2025-05-15",
        filed_date="2025-06-20",
        policy_number="POL-AUTO-67890",
        coverage_limit=100000.00,
        policy_start_date="2025-04-01",
        policy_end_date="2026-04-01",
        jurisdiction="US-NY",
        documents=[
            ClaimDocument(
                doc_id="D010",
                doc_type="claim_form",
                filename="claim.pdf",
                uploaded_at=datetime.now(),
            ),
        ],
        claim_history=[
            ClaimHistory(
                claim_id="HIST-001",
                claim_type="AUTO",
                amount=25000.00,
                date="2024-06-01",
                status="paid",
            ),
            ClaimHistory(
                claim_id="HIST-002",
                claim_type="AUTO",
                amount=15000.00,
                date="2024-11-15",
                status="paid",
            ),
            ClaimHistory(
                claim_id="HIST-003",
                claim_type="HOME",
                amount=30000.00,
                date="2025-02-01",
                status="paid",
            ),
        ],
    )


@pytest.fixture
def health_claim_incomplete() -> ClaimData:
    """Health claim with missing documents."""
    return ClaimData(
        claim_id="TEST-003",
        claimant_name="Robert Johnson",
        claim_type=ClaimType.HEALTH,
        amount=8500.00,
        description="Emergency surgery for appendicitis. Hospital stay of 3 days.",
        incident_date="2025-05-20",
        filed_date="2025-05-25",
        policy_number="POL-HEALTH-11111",
        coverage_limit=100000.00,
        policy_start_date="2024-06-01",
        policy_end_date="2025-06-01",
        jurisdiction="US-TX",
        documents=[
            ClaimDocument(
                doc_id="D020",
                doc_type="claim_form",
                filename="health_claim.pdf",
                uploaded_at=datetime.now(),
            ),
        ],  # Missing: medical_records, itemized_bill, referral_letter
        claim_history=[],
    )


@pytest.fixture
def home_damage_claim() -> ClaimData:
    """Home damage claim needing adjuster review."""
    return ClaimData(
        claim_id="TEST-004",
        claimant_name="Maria Garcia",
        claim_type=ClaimType.HOME,
        amount=35000.00,
        description="Storm damage to roof and flooding in basement. Multiple rooms affected.",
        incident_date="2025-04-10",
        filed_date="2025-04-15",
        policy_number="POL-HOME-22222",
        coverage_limit=250000.00,
        policy_start_date="2023-01-01",
        policy_end_date="2026-01-01",
        jurisdiction="US-FL",
        documents=[
            ClaimDocument(doc_id="D030", doc_type="claim_form", filename="home_claim.pdf", uploaded_at=datetime.now()),
            ClaimDocument(doc_id="D031", doc_type="damage_photos", filename="roof_damage.jpg", uploaded_at=datetime.now()),
            ClaimDocument(doc_id="D032", doc_type="incident_report", filename="weather_report.pdf", uploaded_at=datetime.now()),
            ClaimDocument(doc_id="D033", doc_type="repair_estimate", filename="contractor_estimate.pdf", uploaded_at=datetime.now()),
            ClaimDocument(doc_id="D034", doc_type="property_deed", filename="deed.pdf", uploaded_at=datetime.now()),
        ],
        claim_history=[],
    )


@pytest.fixture
def travel_claim() -> ClaimData:
    """Travel claim with potential compliance issues."""
    return ClaimData(
        claim_id="TEST-005",
        claimant_name="Alex Chen",
        claim_type=ClaimType.TRAVEL,
        amount=3200.00,
        description="Flight cancellation and lost luggage during international trip.",
        incident_date="2025-03-01",
        filed_date="2025-06-15",
        policy_number="POL-TRAVEL-33333",
        coverage_limit=10000.00,
        policy_start_date="2025-01-01",
        policy_end_date="2025-12-31",
        jurisdiction="DEFAULT",
        documents=[
            ClaimDocument(doc_id="D040", doc_type="claim_form", filename="travel_claim.pdf", uploaded_at=datetime.now()),
            ClaimDocument(doc_id="D041", doc_type="travel_itinerary", filename="itinerary.pdf", uploaded_at=datetime.now()),
            ClaimDocument(doc_id="D042", doc_type="receipts", filename="receipts.pdf", uploaded_at=datetime.now()),
        ],
        claim_history=[],
    )
