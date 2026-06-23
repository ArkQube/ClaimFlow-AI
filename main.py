"""
ClaimFlow AI — Main Application
=================================
FastAPI application serving as the API layer for the
ClaimFlow AI claims orchestration system.

Endpoints:
    POST /api/claims              — Submit a new claim
    GET  /api/claims/{id}         — Get claim status
    POST /api/claims/{id}/process — Process claim through stages
    POST /api/claims/{id}/review  — Submit human review decision
    POST /api/claims/{id}/fraud   — Run fraud detection
    POST /api/claims/{id}/comply  — Run compliance check
    POST /api/claims/{id}/comm    — Generate communication
    GET  /api/cases/review        — Get cases needing review
    GET  /api/health              — Health check
    POST /api/demo/run            — Run full demo pipeline
"""

import asyncio
import json
import logging
import os
import sys
from datetime import datetime, date
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv

load_dotenv()

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from agents.models import (
    ClaimData,
    ClaimDocument,
    ClaimHistory,
    ClaimType,
    CommunicationType,
)
from orchestrator import ClaimsOrchestrator

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(name)-30s | %(levelname)-7s | %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("claimflow")

# ── FastAPI App ──────────────────────────────────────────────
app = FastAPI(
    title="ClaimFlow AI",
    description=(
        "🛡️ Intelligent Insurance Claims Orchestration — "
        "Multi-agent system powered by UiPath Maestro Case, LangChain & CrewAI"
    ),
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Global orchestrator instance
orchestrator = ClaimsOrchestrator()


# ── Request / Response Models ────────────────────────────────
class ClaimSubmission(BaseModel):
    """Request body for claim submission."""
    claim_id: Optional[str] = None
    claimant_name: str
    claim_type: str = "AUTO"
    amount: float
    description: str
    incident_date: str
    filed_date: Optional[str] = None
    policy_number: Optional[str] = None
    coverage_limit: Optional[float] = None
    policy_start_date: Optional[str] = None
    policy_end_date: Optional[str] = None
    jurisdiction: Optional[str] = "DEFAULT"
    documents: Optional[list[dict]] = None
    claim_history: Optional[list[dict]] = None


class ReviewDecision(BaseModel):
    """Request body for human review decision."""
    decision: str  # APPROVE or DENY
    reviewer: str = "Claims Adjuster"
    notes: str = ""


class CommunicationRequest(BaseModel):
    """Request body for generating communication."""
    comm_type: str  # acknowledgment, status_update, etc.
    context: Optional[dict] = None


# ── Helper Functions ─────────────────────────────────────────
def _submission_to_claim_data(sub: ClaimSubmission) -> ClaimData:
    """Convert a ClaimSubmission to ClaimData model."""
    import uuid

    documents = []
    if sub.documents:
        for doc in sub.documents:
            documents.append(
                ClaimDocument(
                    doc_id=doc.get("doc_id", str(uuid.uuid4())[:8]),
                    doc_type=doc.get("doc_type", "unknown"),
                    filename=doc.get("filename", "document.pdf"),
                    uploaded_at=datetime.now(),
                )
            )

    history = []
    if sub.claim_history:
        for h in sub.claim_history:
            history.append(
                ClaimHistory(
                    claim_id=h.get("claim_id", "N/A"),
                    claim_type=h.get("claim_type", "AUTO"),
                    amount=float(h.get("amount", 0)),
                    date=h.get("date", "2024-01-01"),
                    status=h.get("status", "closed"),
                )
            )

    return ClaimData(
        claim_id=sub.claim_id or f"CLM-{uuid.uuid4().hex[:8].upper()}",
        claimant_name=sub.claimant_name,
        claim_type=ClaimType(sub.claim_type.upper()) if sub.claim_type else ClaimType.AUTO,
        amount=sub.amount,
        description=sub.description,
        incident_date=sub.incident_date,
        filed_date=sub.filed_date or datetime.now().strftime("%Y-%m-%d"),
        policy_number=sub.policy_number,
        coverage_limit=sub.coverage_limit,
        policy_start_date=sub.policy_start_date,
        policy_end_date=sub.policy_end_date,
        jurisdiction=sub.jurisdiction,
        documents=documents,
        claim_history=history,
    )


# ── API Endpoints ────────────────────────────────────────────

@app.get("/api/health")
async def health_check():
    """Health check endpoint."""
    return {
        "status": "healthy",
        "service": "ClaimFlow AI",
        "version": "1.0.0",
        "timestamp": datetime.now().isoformat(),
        "demo_mode": orchestrator.config.demo_mode,
        "agents": {
            "triage": "active",
            "fraud_detection": "active",
            "compliance": "active",
            "communication": "active",
        },
    }


@app.post("/api/claims")
async def submit_claim(submission: ClaimSubmission):
    """Submit a new insurance claim."""
    try:
        claim = _submission_to_claim_data(submission)
        case = await orchestrator.submit_claim(claim)
        logger.info("✅ Claim %s submitted successfully", claim.claim_id)
        return {
            "status": "success",
            "message": f"Claim {claim.claim_id} submitted successfully",
            "case": case.to_dict(),
        }
    except Exception as e:
        logger.error("❌ Claim submission failed: %s", e)
        raise HTTPException(status_code=400, detail=str(e))


@app.get("/api/claims/{claim_id}")
async def get_claim(claim_id: str):
    """Get the current status of a claim."""
    case = orchestrator.get_case(claim_id)
    if not case:
        raise HTTPException(status_code=404, detail=f"Claim {claim_id} not found")
    return {"status": "success", "case": case.to_dict()}


@app.post("/api/claims/{claim_id}/process")
async def process_claim(claim_id: str):
    """Process a claim through its next stages."""
    try:
        case = await orchestrator.process_claim(claim_id)
        return {
            "status": "success",
            "message": f"Claim {claim_id} processed to stage: {case.current_stage.value}",
            "case": case.to_dict(),
        }
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        logger.error("❌ Processing failed for %s: %s", claim_id, e)
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/claims/{claim_id}/review")
async def submit_review(claim_id: str, decision: ReviewDecision):
    """Submit a human review decision for a claim."""
    try:
        case = await orchestrator.approve_human_review(
            claim_id=claim_id,
            decision=decision.decision,
            reviewer=decision.reviewer,
            notes=decision.notes,
        )
        return {
            "status": "success",
            "message": f"Review decision '{decision.decision}' applied to claim {claim_id}",
            "case": case.to_dict(),
        }
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/claims/{claim_id}/fraud")
async def run_fraud_check(claim_id: str):
    """Run fraud detection on a claim."""
    case = orchestrator.get_case(claim_id)
    if not case:
        raise HTTPException(status_code=404, detail=f"Claim {claim_id} not found")

    result = await orchestrator.fraud_agent.analyze(case.claim)
    case.fraud_assessment = result
    return {
        "status": "success",
        "fraud_assessment": result.model_dump(),
    }


@app.post("/api/claims/{claim_id}/comply")
async def run_compliance_check(claim_id: str):
    """Run compliance check on a claim."""
    case = orchestrator.get_case(claim_id)
    if not case:
        raise HTTPException(status_code=404, detail=f"Claim {claim_id} not found")

    result = await orchestrator.compliance_agent.check(case.claim)
    case.compliance_result = result
    return {
        "status": "success",
        "compliance_result": result.model_dump(),
    }


@app.post("/api/claims/{claim_id}/comm")
async def generate_communication(claim_id: str, req: CommunicationRequest):
    """Generate a communication for a claim."""
    case = orchestrator.get_case(claim_id)
    if not case:
        raise HTTPException(status_code=404, detail=f"Claim {claim_id} not found")

    try:
        comm_type = CommunicationType(req.comm_type.upper())
    except ValueError:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid communication type: {req.comm_type}. "
            f"Valid types: {[t.value for t in CommunicationType]}",
        )

    result = await orchestrator.communication_agent.generate(
        case.claim, comm_type, req.context
    )
    case.communications.append(result)
    return {
        "status": "success",
        "communication": result.model_dump(),
    }


@app.get("/api/cases/review")
async def get_cases_for_review():
    """Get all cases requiring human review."""
    cases = orchestrator.get_cases_requiring_review()
    return {
        "status": "success",
        "count": len(cases),
        "cases": cases,
    }


@app.get("/api/cases")
async def get_all_cases():
    """Get all cases."""
    cases = orchestrator.get_all_cases()
    return {
        "status": "success",
        "count": len(cases),
        "cases": cases,
    }


# ── Demo Endpoint ────────────────────────────────────────────

@app.post("/api/demo/run")
async def run_demo():
    """
    Run a full demo of the ClaimFlow AI pipeline.
    Loads sample claims and processes them through all stages.
    """
    logger.info("=" * 60)
    logger.info("🚀 CLAIMFLOW AI — DEMO MODE")
    logger.info("=" * 60)

    sample_file = Path(__file__).parent / "data" / "sample_claims.json"
    if not sample_file.exists():
        raise HTTPException(status_code=500, detail="Sample claims file not found")

    with open(sample_file, "r") as f:
        sample_data = json.load(f)

    results = []
    claims = sample_data.get("claims", sample_data) if isinstance(sample_data, dict) else sample_data

    for i, claim_data in enumerate(claims[:3]):  # Process first 3 for demo
        logger.info("\n" + "─" * 50)
        logger.info("📋 Processing sample claim %d/%d", i + 1, min(len(claims), 3))
        logger.info("─" * 50)

        try:
            # Build ClaimData from sample
            documents = []
            for doc in claim_data.get("documents", []):
                documents.append(
                    ClaimDocument(
                        doc_id=doc.get("doc_id", f"DOC-{i}"),
                        doc_type=doc.get("doc_type", "claim_form"),
                        filename=doc.get("filename", "document.pdf"),
                        uploaded_at=datetime.now(),
                    )
                )

            history = []
            for h in claim_data.get("claim_history", []):
                history.append(
                    ClaimHistory(
                        claim_id=h.get("claim_id", "N/A"),
                        claim_type=h.get("claim_type", "AUTO"),
                        amount=float(h.get("amount", 0)),
                        date=h.get("date", "2024-01-01"),
                        status=h.get("status", "closed"),
                    )
                )

            claim = ClaimData(
                claim_id=claim_data.get("claim_id", f"DEMO-{i+1:03d}"),
                claimant_name=claim_data.get("claimant_name", "Demo User"),
                claim_type=ClaimType(claim_data.get("claim_type", "AUTO")),
                amount=float(claim_data.get("amount", 1000)),
                description=claim_data.get("description", "Demo claim"),
                incident_date=claim_data.get("incident_date", "2025-01-15"),
                filed_date=claim_data.get("filed_date", "2025-01-20"),
                policy_number=claim_data.get("policy_number"),
                coverage_limit=float(claim_data.get("coverage_limit", 50000)),
                policy_start_date=claim_data.get("policy_start_date"),
                policy_end_date=claim_data.get("policy_end_date"),
                jurisdiction=claim_data.get("jurisdiction", "DEFAULT"),
                documents=documents,
                claim_history=history,
            )

            # Submit and process
            case = await orchestrator.submit_claim(claim)
            case = await orchestrator.process_claim(claim.claim_id)

            # If human review needed, auto-approve for demo
            if case.requires_human_review:
                logger.info("👤 Human review required — auto-approving for demo")
                case = await orchestrator.approve_human_review(
                    claim.claim_id,
                    decision="APPROVE",
                    reviewer="Demo Auto-Reviewer",
                    notes="Auto-approved during demo run",
                )

            results.append({
                "claim_id": claim.claim_id,
                "final_stage": case.current_stage.value,
                "settlement_amount": case.settlement_amount,
                "fraud_risk": case.fraud_assessment.risk_level.value if case.fraud_assessment else None,
                "compliant": case.compliance_result.is_compliant if case.compliance_result else None,
                "audit_entries": len(case.audit_trail),
            })

            logger.info("✅ Claim %s → %s", claim.claim_id, case.current_stage.value)

        except Exception as e:
            logger.error("❌ Error processing sample claim %d: %s", i + 1, e)
            results.append({"claim_id": f"DEMO-{i+1:03d}", "error": str(e)})

    logger.info("\n" + "=" * 60)
    logger.info("🏁 DEMO COMPLETE — %d claims processed", len(results))
    logger.info("=" * 60)

    return {
        "status": "success",
        "message": f"Demo complete — {len(results)} claims processed",
        "results": results,
        "all_cases": orchestrator.get_all_cases(),
    }


# ── CLI Entry Point ──────────────────────────────────────────

def run_cli_demo():
    """Run the demo from command line with rich output."""
    try:
        from rich.console import Console
        from rich.table import Table
        from rich.panel import Panel
        console = Console()
    except ImportError:
        console = None

    if console:
        console.print(Panel.fit(
            "[bold cyan]🛡️ ClaimFlow AI[/bold cyan]\n"
            "[dim]Intelligent Insurance Claims Orchestration[/dim]\n"
            "[dim]UiPath AgentHack 2026 | Track 1: Maestro Case[/dim]",
            border_style="cyan",
        ))

    print("\nStarting ClaimFlow AI server...")
    print("API docs available at: http://localhost:8000/docs")
    print("Run demo: POST http://localhost:8000/api/demo/run\n")

    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000, log_level="info")


if __name__ == "__main__":
    run_cli_demo()
