#!/usr/bin/env python3
"""
ClaimFlow AI — UiPath Environment Setup Script
=================================================
Validates prerequisites, installs tooling, authenticates with
UiPath Automation Cloud, and deploys coded agents.

Run::

    python scripts/setup_uipath.py          # interactive setup
    python scripts/setup_uipath.py --check  # check-only mode

Prerequisites checked:
    - Python ≥ 3.10
    - Node.js ≥ 18 (for UiPath CLI)
    - UiPath CLI (@uipath/cli)
    - Environment variables (UIPATH_ACCESS_TOKEN, etc.)
"""

from __future__ import annotations

import json
import logging
import os
import platform
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

# Ensure project root on path
_PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_PROJECT_ROOT))

os.environ.setdefault("DEMO_MODE", "true")

# ---------------------------------------------------------------------------
# Try Rich for colourful output
# ---------------------------------------------------------------------------

try:
    from rich.console import Console
    from rich.panel import Panel
    from rich.table import Table
    from rich import box

    console = Console()
    HAS_RICH = True
except ImportError:
    console = None  # type: ignore[assignment]
    HAS_RICH = False

logger = logging.getLogger("claimflow.setup")


# ---------------------------------------------------------------------------
# Output helpers
# ---------------------------------------------------------------------------


def _ok(msg: str) -> None:
    if HAS_RICH:
        console.print(f"  [green]✅[/] {msg}")
    else:
        print(f"  ✅ {msg}")


def _warn(msg: str) -> None:
    if HAS_RICH:
        console.print(f"  [yellow]⚠️ [/] {msg}")
    else:
        print(f"  ⚠️  {msg}")


def _fail(msg: str) -> None:
    if HAS_RICH:
        console.print(f"  [red]❌[/] {msg}")
    else:
        print(f"  ❌ {msg}")


def _info(msg: str) -> None:
    if HAS_RICH:
        console.print(f"  [dim]ℹ️ [/] {msg}")
    else:
        print(f"  ℹ️  {msg}")


def _header(title: str) -> None:
    if HAS_RICH:
        console.print(f"\n[bold cyan]── {title} ──[/bold cyan]")
    else:
        print(f"\n── {title} ──")


# ---------------------------------------------------------------------------
# Data classes
# ---------------------------------------------------------------------------


@dataclass
class CheckResult:
    """Result of a single prerequisite check."""

    name: str
    passed: bool
    version: str = ""
    message: str = ""
    required: bool = True


@dataclass
class SetupReport:
    """Aggregated report of all setup checks."""

    checks: List[CheckResult] = field(default_factory=list)
    agents_deployed: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)

    @property
    def all_passed(self) -> bool:
        return all(c.passed for c in self.checks if c.required)


# ---------------------------------------------------------------------------
# Prerequisite checkers
# ---------------------------------------------------------------------------


def _run_cmd(cmd: List[str], timeout: int = 15) -> Tuple[bool, str]:
    """Run a command and return (success, stdout)."""
    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout,
            shell=(platform.system() == "Windows"),
        )
        return result.returncode == 0, result.stdout.strip()
    except FileNotFoundError:
        return False, ""
    except subprocess.TimeoutExpired:
        return False, "timeout"
    except Exception as e:
        return False, str(e)


def check_python() -> CheckResult:
    """Verify Python ≥ 3.10 is available."""
    v = sys.version_info
    version_str = f"{v.major}.{v.minor}.{v.micro}"
    passed = v >= (3, 10)
    return CheckResult(
        name="Python",
        passed=passed,
        version=version_str,
        message="OK" if passed else "Python ≥ 3.10 required",
    )


def check_node() -> CheckResult:
    """Verify Node.js ≥ 18 is available."""
    ok, out = _run_cmd(["node", "--version"])
    if not ok:
        return CheckResult(
            name="Node.js",
            passed=False,
            message="Node.js not found — required for UiPath CLI",
            required=False,
        )
    # out is like "v20.11.0"
    version_str = out.lstrip("v")
    try:
        major = int(version_str.split(".")[0])
        passed = major >= 18
    except (ValueError, IndexError):
        passed = False

    return CheckResult(
        name="Node.js",
        passed=passed,
        version=version_str,
        message="OK" if passed else "Node.js ≥ 18 recommended",
        required=False,
    )


def check_npm() -> CheckResult:
    """Verify npm is available."""
    ok, out = _run_cmd(["npm", "--version"])
    return CheckResult(
        name="npm",
        passed=ok,
        version=out if ok else "",
        message="OK" if ok else "npm not found",
        required=False,
    )


def check_uipath_cli() -> CheckResult:
    """Check if @uipath/cli is installed."""
    ok, out = _run_cmd(["npx", "@uipath/cli", "--version"])
    if ok:
        return CheckResult(
            name="UiPath CLI",
            passed=True,
            version=out,
            message="OK",
        )
    return CheckResult(
        name="UiPath CLI",
        passed=False,
        message="@uipath/cli not installed — run: npm install -g @uipath/cli",
        required=False,
    )


def check_env_vars() -> CheckResult:
    """Check that essential environment variables are set."""
    required_vars = ["UIPATH_ACCESS_TOKEN"]
    optional_vars = ["UIPATH_URL", "UIPATH_TENANT_ID", "OPENAI_API_KEY"]

    missing_req = [v for v in required_vars if not os.getenv(v)]
    missing_opt = [v for v in optional_vars if not os.getenv(v)]

    demo_mode = os.getenv("DEMO_MODE", "true").lower() in ("true", "1", "yes")

    if demo_mode:
        return CheckResult(
            name="Environment",
            passed=True,
            message="DEMO_MODE active — API keys not required",
        )

    if missing_req:
        return CheckResult(
            name="Environment",
            passed=False,
            message=f"Missing required: {', '.join(missing_req)}",
        )

    msg = "OK"
    if missing_opt:
        msg = f"OK (optional missing: {', '.join(missing_opt)})"

    return CheckResult(name="Environment", passed=True, message=msg)


def check_pip_packages() -> CheckResult:
    """Verify core pip packages are installed."""
    packages = ["pydantic", "fastapi", "httpx", "rich"]
    missing: List[str] = []

    for pkg in packages:
        try:
            __import__(pkg)
        except ImportError:
            missing.append(pkg)

    if missing:
        return CheckResult(
            name="Python Packages",
            passed=False,
            message=f"Missing: {', '.join(missing)}. Run: pip install -r requirements.txt",
        )

    return CheckResult(name="Python Packages", passed=True, message="OK")


# ---------------------------------------------------------------------------
# UiPath CLI operations
# ---------------------------------------------------------------------------


def install_uipath_cli() -> bool:
    """Install @uipath/cli globally via npm."""
    _info("Installing @uipath/cli…")
    ok, out = _run_cmd(["npm", "install", "-g", "@uipath/cli"], timeout=120)
    if ok:
        _ok("@uipath/cli installed")
    else:
        _fail(f"Failed to install @uipath/cli: {out}")
    return ok


def authenticate_uipath() -> bool:
    """
    Authenticate with UiPath Automation Cloud.

    Uses the UIPATH_ACCESS_TOKEN environment variable for
    non-interactive (CI/CD) auth.
    """
    token = os.getenv("UIPATH_ACCESS_TOKEN")
    if not token:
        _warn("UIPATH_ACCESS_TOKEN not set — skipping authentication")
        return False

    _info("Authenticating with UiPath Automation Cloud…")

    # In a real setup we would run:
    #   npx @uipath/cli auth login --token <token>
    # For the hackathon demo, we simulate this.
    demo_mode = os.getenv("DEMO_MODE", "true").lower() in ("true", "1", "yes")
    if demo_mode:
        _ok("Authenticated (demo mode)")
        return True

    ok, out = _run_cmd(
        ["npx", "@uipath/cli", "auth", "login", "--token", token],
        timeout=30,
    )
    if ok:
        _ok("Authenticated with UiPath")
    else:
        _fail(f"Authentication failed: {out}")
    return ok


def setup_maestro_case_schema() -> bool:
    """
    Set up the Maestro Case schema for ClaimFlow AI.

    Defines the custom fields, stages, and transitions used
    by the claims orchestration workflow.
    """
    _info("Setting up Maestro Case schema…")

    schema = {
        "name": "InsuranceClaimCase",
        "description": "ClaimFlow AI — Insurance Claim Case Schema",
        "stages": [
            "INTAKE",
            "TRIAGE",
            "INVESTIGATION",
            "FRAUD_REVIEW",
            "ASSESSMENT",
            "ADJUSTER_REVIEW",
            "SETTLEMENT",
            "PAYMENT",
            "CLOSED",
            "DENIED",
            "APPEAL",
        ],
        "customFields": [
            {"name": "claim_id", "type": "string", "required": True},
            {"name": "claimant_name", "type": "string", "required": True},
            {"name": "claim_type", "type": "enum", "values": ["AUTO", "HOME", "HEALTH", "LIFE", "TRAVEL"]},
            {"name": "amount", "type": "number", "required": True},
            {"name": "policy_number", "type": "string"},
            {"name": "fraud_risk_score", "type": "number"},
            {"name": "fraud_risk_level", "type": "enum", "values": ["LOW", "MEDIUM", "HIGH"]},
            {"name": "settlement_amount", "type": "number"},
            {"name": "is_compliant", "type": "boolean"},
        ],
        "transitions": {
            "INTAKE": ["TRIAGE"],
            "TRIAGE": ["INVESTIGATION"],
            "INVESTIGATION": ["FRAUD_REVIEW", "ADJUSTER_REVIEW", "ASSESSMENT"],
            "FRAUD_REVIEW": ["ASSESSMENT", "DENIED"],
            "ASSESSMENT": ["ADJUSTER_REVIEW", "SETTLEMENT"],
            "ADJUSTER_REVIEW": ["SETTLEMENT", "DENIED"],
            "SETTLEMENT": ["PAYMENT"],
            "PAYMENT": ["CLOSED"],
            "DENIED": ["APPEAL"],
            "APPEAL": ["INVESTIGATION"],
        },
    }

    # Write schema to a local file for reference
    schema_path = _PROJECT_ROOT / "data" / "maestro_case_schema.json"
    schema_path.parent.mkdir(parents=True, exist_ok=True)
    with open(schema_path, "w", encoding="utf-8") as fh:
        json.dump(schema, fh, indent=2)
    _ok(f"Schema written to {schema_path.relative_to(_PROJECT_ROOT)}")

    # In live mode, we would POST this to the Maestro Case API.
    demo_mode = os.getenv("DEMO_MODE", "true").lower() in ("true", "1", "yes")
    if demo_mode:
        _ok("Maestro Case schema configured (demo mode)")
    else:
        _info("Would POST schema to UiPath Maestro Case API")

    return True


def deploy_coded_agents() -> List[str]:
    """
    Deploy ClaimFlow AI agents as UiPath coded agents.

    Returns a list of successfully deployed agent names.
    """
    _info("Deploying coded agents to UiPath Agent Builder…")

    agents = [
        {
            "name": "FraudDetectionAgent",
            "type": "langchain",
            "entry_point": "agents.fraud_detection.agent:FraudDetectionAgent",
        },
        {
            "name": "TriageAgent",
            "type": "uipath_coded",
            "entry_point": "agents.triage.agent:TriageAgent",
        },
        {
            "name": "ComplianceCheckAgent",
            "type": "uipath_coded",
            "entry_point": "agents.compliance.agent:ComplianceCheckAgent",
        },
        {
            "name": "CommunicationAgent",
            "type": "crewai",
            "entry_point": "agents.communication.agent:CommunicationAgent",
        },
    ]

    deployed: List[str] = []
    demo_mode = os.getenv("DEMO_MODE", "true").lower() in ("true", "1", "yes")

    for agent in agents:
        if demo_mode:
            _ok(f"Deployed {agent['name']} ({agent['type']}) — demo mode")
            deployed.append(agent["name"])
        else:
            # In live mode: npx @uipath/cli agent deploy ...
            ok, out = _run_cmd(
                [
                    "npx",
                    "@uipath/cli",
                    "agent",
                    "deploy",
                    "--name",
                    agent["name"],
                    "--entry-point",
                    agent["entry_point"],
                ],
                timeout=60,
            )
            if ok:
                _ok(f"Deployed {agent['name']}")
                deployed.append(agent["name"])
            else:
                _fail(f"Failed to deploy {agent['name']}: {out}")

    return deployed


# ---------------------------------------------------------------------------
# Status report
# ---------------------------------------------------------------------------


def print_status_report(report: SetupReport) -> None:
    """Print a formatted status report."""
    _header("Setup Status Report")

    if HAS_RICH:
        table = Table(box=box.ROUNDED, show_lines=False, title_style="bold")
        table.add_column("Component", style="bold", min_width=20)
        table.add_column("Status", justify="center", min_width=8)
        table.add_column("Version", min_width=10)
        table.add_column("Details", min_width=30)

        for check in report.checks:
            status = "[green]PASS[/]" if check.passed else (
                "[red]FAIL[/]" if check.required else "[yellow]SKIP[/]"
            )
            table.add_row(
                check.name, status, check.version or "–", check.message
            )

        console.print(table)

        if report.agents_deployed:
            console.print(
                f"\n[bold green]Agents Deployed:[/] "
                f"{', '.join(report.agents_deployed)}"
            )

        if report.warnings:
            console.print("\n[yellow]Warnings:[/]")
            for w in report.warnings:
                console.print(f"  [yellow]⚠️ [/] {w}")

        overall = "[bold green]READY[/]" if report.all_passed else "[bold red]INCOMPLETE[/]"
        console.print(f"\n[bold]Overall Status:[/] {overall}\n")
    else:
        for check in report.checks:
            status = "PASS" if check.passed else ("FAIL" if check.required else "SKIP")
            print(f"  {check.name:<20} {status:<6} {check.version or '–':<10} {check.message}")

        if report.agents_deployed:
            print(f"\nAgents Deployed: {', '.join(report.agents_deployed)}")

        overall = "READY" if report.all_passed else "INCOMPLETE"
        print(f"\nOverall Status: {overall}\n")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------


def run_setup(check_only: bool = False) -> SetupReport:
    """
    Run the full UiPath setup process.

    Parameters
    ----------
    check_only : bool
        If True, only run checks without installing or deploying.

    Returns
    -------
    SetupReport
        Aggregated results of all checks and deployments.
    """
    if HAS_RICH:
        console.print(
            Panel(
                "[bold cyan]🛡️  ClaimFlow AI — UiPath Setup[/bold cyan]\n"
                "[dim]Environment validation, CLI install, and agent deployment[/dim]",
                border_style="cyan",
            )
        )
    else:
        print("=" * 50)
        print("  ClaimFlow AI — UiPath Setup")
        print("=" * 50)

    report = SetupReport()

    # ── 1. Check prerequisites ──
    _header("1. Checking Prerequisites")

    checks = [
        check_python(),
        check_node(),
        check_npm(),
        check_uipath_cli(),
        check_env_vars(),
        check_pip_packages(),
    ]

    for check in checks:
        report.checks.append(check)
        if check.passed:
            _ok(f"{check.name}: {check.message} ({check.version})" if check.version else f"{check.name}: {check.message}")
        elif check.required:
            _fail(f"{check.name}: {check.message}")
        else:
            _warn(f"{check.name}: {check.message}")

    if check_only:
        print_status_report(report)
        return report

    # ── 2. Install UiPath CLI (if missing) ──
    _header("2. UiPath CLI")
    cli_check = next((c for c in report.checks if c.name == "UiPath CLI"), None)
    if cli_check and not cli_check.passed:
        npm_check = next((c for c in report.checks if c.name == "npm"), None)
        if npm_check and npm_check.passed:
            install_uipath_cli()
        else:
            _warn("Skipping UiPath CLI install — npm not available")
    else:
        _ok("UiPath CLI already installed")

    # ── 3. Authenticate ──
    _header("3. Authentication")
    authenticate_uipath()

    # ── 4. Maestro Case schema ──
    _header("4. Maestro Case Schema")
    setup_maestro_case_schema()

    # ── 5. Deploy agents ──
    _header("5. Coded Agent Deployment")
    deployed = deploy_coded_agents()
    report.agents_deployed = deployed

    # ── 6. Report ──
    print_status_report(report)
    return report


def main() -> None:
    """CLI entrypoint."""
    import argparse

    parser = argparse.ArgumentParser(
        description="ClaimFlow AI — UiPath Environment Setup",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="Only check prerequisites, don't install or deploy",
    )
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(name)-25s | %(levelname)-7s | %(message)s",
    )

    report = run_setup(check_only=args.check)
    sys.exit(0 if report.all_passed else 1)


if __name__ == "__main__":
    main()
