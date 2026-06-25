#!/usr/bin/env python3
"""
ClaimFlow AI — Interactive Demo Runner
========================================
Standalone script that demonstrates the full ClaimFlow AI pipeline
with rich terminal output including progress bars, formatted tables,
colour-coded risk levels, and a summary report.

Run::

    python scripts/demo_runner.py            # process all 5 sample claims
    python scripts/demo_runner.py --limit 3  # process first 3 only

Requires ``DEMO_MODE=true`` (the default) so no API keys are needed.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

# Ensure the project root is on sys.path so imports work when run
# from the scripts/ directory.
_PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_PROJECT_ROOT))

os.environ.setdefault("DEMO_MODE", "true")

from agents.config import get_config  # noqa: E402
from agents.models import (  # noqa: E402
    CaseStage,
    ClaimData,
    ClaimDocument,
    ClaimHistory,
    ClaimType,
    CommunicationType,
    RiskLevel,
)
from orchestrator import ClaimCase, ClaimsOrchestrator  # noqa: E402

# ---------------------------------------------------------------------------
# Try to import Rich — fall back gracefully if unavailable
# ---------------------------------------------------------------------------

try:
    from rich.console import Console
    from rich.layout import Layout
    from rich.live import Live
    from rich.panel import Panel
    from rich.progress import (
        BarColumn,
        Progress,
        SpinnerColumn,
        TextColumn,
        TimeElapsedColumn,
    )
    from rich.table import Table
    from rich.text import Text
    from rich.tree import Tree
    from rich import box

    HAS_RICH = True
except ImportError:
    HAS_RICH = False

logger = logging.getLogger("claimflow.demo")


# ── Constants ────────────────────────────────────────────────────────────────

BANNER = r"""
   _____ _       _           _____ _                        _    ___
  / ____| |     (_)         |  ___| |                 /\   | |  |_ _|
 | |    | | __ _ _ _ __ ___ | |_  | | _____      __  /  \  | |   | |
 | |    | |/ _` | | '_ ` _ \|  _| | |/ _ \ \ /\ / / / /\ \ | |   | |
 | |____| | (_| | | | | | | | |   | | (_) \ V  V / / ____ \| |  _| |_
  \_____|_|\__,_|_|_| |_| |_\_|   |_|\___/ \_/\_/ /_/    \_\_| |_____|

"""

TAGLINE = "🛡️  Intelligent Insurance Claims Orchestration"
SUBTITLE = "UiPath AgentHack 2026  •  Track 1: Maestro Case"


# ── Risk level colour helpers ────────────────────────────────────────────────

_RISK_COLOURS = {
    "LOW": "green",
    "MEDIUM": "yellow",
    "HIGH": "red bold",
}

_STAGE_STYLES = {
    CaseStage.CLOSED.value: "green",
    CaseStage.DENIED.value: "red",
    CaseStage.FRAUD_REVIEW.value: "red bold",
    CaseStage.ADJUSTER_REVIEW.value: "yellow",
}


def _risk_style(level: str) -> str:
    return _RISK_COLOURS.get(level, "white")


def _stage_style(stage: str) -> str:
    return _STAGE_STYLES.get(stage, "cyan")


# ── Helpers: load sample claims ─────────────────────────────────────────────


def _load_sample_claims(limit: Optional[int] = None) -> List[Dict[str, Any]]:
    """Load sample claims from data/sample_claims.json."""
    sample_path = _PROJECT_ROOT / "data" / "sample_claims.json"
    if not sample_path.exists():
        raise FileNotFoundError(
            f"Sample claims file not found at {sample_path}. "
            f"Make sure you are in the project root."
        )

    with open(sample_path, "r", encoding="utf-8") as fh:
        data = json.load(fh)

    claims: list = data.get("claims", data) if isinstance(data, dict) else data
    if limit:
        claims = claims[:limit]

    logger.info("Loaded %d sample claims from %s", len(claims), sample_path)
    return claims


def _raw_to_claim_data(raw: Dict[str, Any]) -> ClaimData:
    """Convert a raw JSON claim record into a ClaimData model."""
    # Extract nested fields
    policyholder = raw.get("policyholder", {})
    incident = raw.get("incident", {})

    documents = [
        ClaimDocument(
            doc_type=d.get("type", "unknown"),
            filename=d.get("filename", "document.pdf"),
        )
        for d in raw.get("documents", [])
    ]

    history = [
        ClaimHistory(
            claim_id=h.get("claim_id", "N/A"),
            claim_type=h.get("type", "AUTO"),
            amount=float(h.get("amount", 0)),
            date=h.get("date", "2024-01-01"),
            status=h.get("status", "closed"),
        )
        for h in raw.get("prior_claims", [])
    ]

    # Map claim type
    raw_type = raw.get("type", "auto").upper()
    try:
        claim_type = ClaimType(raw_type)
    except ValueError:
        claim_type = ClaimType.UNKNOWN

    return ClaimData(
        claim_id=raw.get("claim_id", "DEMO-001"),
        claimant_name=policyholder.get("name", "Demo Claimant"),
        claim_type=claim_type,
        amount=float(raw.get("claim_amount", raw.get("amount", 1000))),
        description=incident.get("description", raw.get("description", "")),
        incident_date=incident.get("date", raw.get("incident_date")),
        filed_date=raw.get("submitted_at", "")[:10] if raw.get("submitted_at") else None,
        policy_number=policyholder.get("policy_number"),
        policy_start_date=policyholder.get("policy_start"),
        policy_end_date=policyholder.get("policy_end"),
        coverage_limit=50000.0,
        jurisdiction="DEFAULT",
        documents=documents,
        claim_history=history,
    )


# ── Core pipeline runner ────────────────────────────────────────────────────


async def _process_single_claim(
    orchestrator: ClaimsOrchestrator,
    claim: ClaimData,
    progress: Optional[Any] = None,
    task_id: Optional[Any] = None,
) -> ClaimCase:
    """Submit and fully process a single claim, auto-approving human reviews."""
    # 1. Submit
    if progress and task_id is not None:
        progress.update(task_id, description=f"[cyan]{claim.claim_id}[/] Submitting…")
    case = await orchestrator.submit_claim(claim)

    # 2. Process through stages
    if progress and task_id is not None:
        progress.update(task_id, description=f"[cyan]{claim.claim_id}[/] Processing…")
    case = await orchestrator.process_claim(claim.claim_id)

    # 3. Auto-approve human reviews for demo
    if case.requires_human_review:
        if progress and task_id is not None:
            progress.update(
                task_id,
                description=f"[cyan]{claim.claim_id}[/] Human review → auto-approve",
            )
        case = await orchestrator.approve_human_review(
            claim.claim_id,
            decision="APPROVE",
            reviewer="Demo Auto-Reviewer",
            notes="Auto-approved during demo run",
        )

    if progress and task_id is not None:
        progress.update(
            task_id,
            description=f"[cyan]{claim.claim_id}[/] ✅ {case.current_stage.value}",
            completed=1,
        )

    return case


# ── Rich output builders ────────────────────────────────────────────────────


def _build_results_table(results: List[Dict[str, Any]]) -> Table:
    """Build a Rich table summarising all processed claims."""
    table = Table(
        title="📊 Claims Processing Results",
        box=box.ROUNDED,
        show_lines=True,
        title_style="bold cyan",
    )

    table.add_column("Claim ID", style="bold", min_width=16)
    table.add_column("Type", min_width=8)
    table.add_column("Amount", justify="right", min_width=12)
    table.add_column("Fraud Risk", min_width=12)
    table.add_column("Score", justify="center", min_width=6)
    table.add_column("Compliant", justify="center", min_width=10)
    table.add_column("Settlement", justify="right", min_width=12)
    table.add_column("Final Stage", min_width=14)
    table.add_column("Audit #", justify="center", min_width=7)

    for r in results:
        risk = r.get("fraud_risk", "N/A")
        stage = r.get("final_stage", "N/A")
        compliant = r.get("compliant")

        table.add_row(
            r.get("claim_id", "?"),
            r.get("claim_type", "?"),
            f"${r.get('amount', 0):,.2f}",
            Text(risk, style=_risk_style(risk)),
            str(r.get("fraud_score", "–")),
            "✅" if compliant else ("❌" if compliant is False else "–"),
            f"${r.get('settlement', 0):,.2f}" if r.get("settlement") else "–",
            Text(stage, style=_stage_style(stage)),
            str(r.get("audit_entries", 0)),
        )

    return table


def _build_audit_tree(case: ClaimCase) -> Tree:
    """Build a Rich tree showing the case audit trail."""
    tree = Tree(
        f"[bold cyan]📋 Audit Trail — {case.claim_id}[/]",
        guide_style="dim",
    )

    for entry in case.audit_trail:
        ts = entry.timestamp.strftime("%H:%M:%S")
        action = entry.action
        actor = entry.actor

        if "ERROR" in action:
            style = "red"
        elif "HUMAN" in action:
            style = "yellow"
        elif "TRANSITION" in action:
            style = "cyan"
        elif "COMPLETED" in action or "CREATED" in action:
            style = "green"
        else:
            style = "white"

        tree.add(
            f"[dim]{ts}[/] [{style}]{action}[/] "
            f"[dim]({actor})[/] {entry.details}"
        )

    return tree


def _build_summary_panel(results: List[Dict[str, Any]], elapsed: float) -> Panel:
    """Build the final summary panel."""
    total = len(results)
    closed = sum(1 for r in results if r.get("final_stage") == "CLOSED")
    denied = sum(1 for r in results if r.get("final_stage") == "DENIED")
    high_risk = sum(1 for r in results if r.get("fraud_risk") == "HIGH")
    total_settlement = sum(r.get("settlement", 0) or 0 for r in results)
    total_claimed = sum(r.get("amount", 0) for r in results)
    compliant = sum(1 for r in results if r.get("compliant") is True)

    lines = [
        f"[bold]Claims Processed:[/]  {total}",
        f"[green]Closed:[/]            {closed}",
        f"[red]Denied:[/]            {denied}",
        f"[red]High Fraud Risk:[/]   {high_risk}",
        f"[green]Compliant:[/]         {compliant}/{total}",
        "",
        f"[bold]Total Claimed:[/]     ${total_claimed:,.2f}",
        f"[bold]Total Settlement:[/]  ${total_settlement:,.2f}",
        f"[dim]Savings:[/]           ${total_claimed - total_settlement:,.2f} "
        f"({((total_claimed - total_settlement) / total_claimed * 100) if total_claimed else 0:.1f}%)",
        "",
        f"[dim]Elapsed Time:[/]      {elapsed:.2f}s",
        f"[dim]Demo Mode:[/]         ✅ Active",
    ]

    return Panel(
        "\n".join(lines),
        title="🏁 Demo Summary",
        border_style="green",
        width=50,
    )


# ── Plain-text fallback (no Rich) ───────────────────────────────────────────


def _print_plain_banner() -> None:
    """Print a simple ASCII banner when Rich is not available."""
    print("=" * 60)
    print("  ClaimFlow AI — Intelligent Insurance Claims Orchestration")
    print("  UiPath AgentHack 2026 • Track 1: Maestro Case")
    print("=" * 60)
    print()


def _print_plain_results(results: List[Dict[str, Any]], elapsed: float) -> None:
    """Print results as a plain table when Rich is not available."""
    print("\n" + "=" * 80)
    print("  RESULTS")
    print("=" * 80)
    hdr = f"{'Claim ID':<18} {'Type':<8} {'Amount':>10} {'Risk':<8} {'Stage':<16} {'Settlement':>12}"
    print(hdr)
    print("-" * 80)
    for r in results:
        print(
            f"{r.get('claim_id', '?'):<18} "
            f"{r.get('claim_type', '?'):<8} "
            f"${r.get('amount', 0):>9,.2f} "
            f"{r.get('fraud_risk', 'N/A'):<8} "
            f"{r.get('final_stage', 'N/A'):<16} "
            f"${r.get('settlement', 0) or 0:>11,.2f}"
        )
    print("-" * 80)
    print(f"\nProcessed {len(results)} claims in {elapsed:.2f}s")


# ── Main ─────────────────────────────────────────────────────────────────────


async def run_demo(limit: Optional[int] = None) -> List[Dict[str, Any]]:
    """
    Run the full ClaimFlow AI demo pipeline.

    Parameters
    ----------
    limit : int, optional
        Maximum number of claims to process.  Defaults to all.

    Returns
    -------
    list[dict]
        Summary results for each processed claim.
    """
    config = get_config()
    console = Console() if HAS_RICH else None

    # ── Banner ──
    if console:
        console.print(
            Panel(
                f"[bold cyan]{BANNER}[/bold cyan]\n"
                f"[bold white]{TAGLINE}[/bold white]\n"
                f"[dim]{SUBTITLE}[/dim]\n"
                f"[dim]Mode: {'🟢 Demo (no API keys needed)' if config.demo_mode else '🔴 Live'}[/dim]",
                border_style="cyan",
                width=72,
            )
        )
    else:
        _print_plain_banner()

    # ── Load claims ──
    raw_claims = _load_sample_claims(limit)
    claims = [_raw_to_claim_data(raw) for raw in raw_claims]

    if console:
        console.print(
            f"\n[bold]📂 Loaded {len(claims)} sample claims[/bold] from "
            f"[dim]data/sample_claims.json[/dim]\n"
        )

    # ── Process ──
    orchestrator = ClaimsOrchestrator()
    results: List[Dict[str, Any]] = []
    cases: List[ClaimCase] = []
    start = time.perf_counter()

    if console:
        progress = Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            BarColumn(bar_width=30),
            TextColumn("[progress.percentage]{task.percentage:>3.0f}%"),
            TimeElapsedColumn(),
            console=console,
        )

        with progress:
            tasks = [
                progress.add_task(
                    f"[cyan]{c.claim_id}[/] Waiting…", total=1
                )
                for c in claims
            ]

            for i, claim in enumerate(claims):
                try:
                    case = await _process_single_claim(
                        orchestrator, claim, progress, tasks[i]
                    )
                    cases.append(case)
                    results.append(_case_to_summary(case, raw_claims[i]))
                except Exception as e:
                    logger.error("Error processing %s: %s", claim.claim_id, e)
                    progress.update(
                        tasks[i],
                        description=f"[red]{claim.claim_id} ❌ Error[/]",
                        completed=1,
                    )
                    results.append({
                        "claim_id": claim.claim_id,
                        "error": str(e),
                    })
    else:
        for i, claim in enumerate(claims):
            print(f"  Processing {claim.claim_id}…", end=" ")
            try:
                case = await _process_single_claim(orchestrator, claim)
                cases.append(case)
                results.append(_case_to_summary(case, raw_claims[i]))
                print(f"→ {case.current_stage.value}")
            except Exception as e:
                print(f"ERROR: {e}")
                results.append({"claim_id": claim.claim_id, "error": str(e)})

    elapsed = time.perf_counter() - start

    # ── Display results ──
    if console:
        console.print()
        console.print(_build_results_table(results))
        console.print()

        # Audit trail for the most interesting case (highest fraud risk)
        if cases:
            interesting = max(
                cases,
                key=lambda c: (
                    c.fraud_assessment.risk_score if c.fraud_assessment else 0
                ),
            )
            console.print(_build_audit_tree(interesting))
            console.print()

        console.print(_build_summary_panel(results, elapsed))
        console.print()
    else:
        _print_plain_results(results, elapsed)

    return results


def _case_to_summary(case: ClaimCase, raw: Dict[str, Any]) -> Dict[str, Any]:
    """Convert a ClaimCase to a summary dict for reporting."""
    return {
        "claim_id": case.claim_id,
        "claim_type": case.claim.claim_type.value,
        "amount": case.claim.amount,
        "fraud_risk": (
            case.fraud_assessment.risk_level.value if case.fraud_assessment else None
        ),
        "fraud_score": (
            case.fraud_assessment.risk_score if case.fraud_assessment else None
        ),
        "compliant": (
            case.compliance_result.is_compliant if case.compliance_result else None
        ),
        "settlement": case.settlement_amount,
        "final_stage": case.current_stage.value,
        "audit_entries": len(case.audit_trail),
        "expected": raw.get("_test_expectations", {}),
    }


# ── CLI entrypoint ───────────────────────────────────────────────────────────


def main() -> None:
    """CLI entrypoint — parse args and run the demo."""
    import argparse

    parser = argparse.ArgumentParser(
        description="ClaimFlow AI — Interactive Demo Runner",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Maximum number of claims to process (default: all)",
    )
    args = parser.parse_args()

    # Suppress noisy httpx / httpcore logs
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)

    asyncio.run(run_demo(limit=args.limit))


if __name__ == "__main__":
    main()
