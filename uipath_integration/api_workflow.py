"""
ClaimFlow AI — UiPath API Workflow Integration
================================================
Create and execute API Workflows on UiPath Automation Cloud.

API Workflows allow ClaimFlow AI to integrate with external
enterprise systems such as:

- **CRM** — update policyholder records, create interactions
- **Payment gateway** — initiate and track claim payouts
- **Document management** — retrieve/store claim documents
- **Notification services** — SMS, email, push

This module provides:

1. Workflow CRUD operations
2. Synchronous and asynchronous execution
3. Pre-built mock workflows for CRM and payment processing
4. Demo mode for offline demonstration

Usage::

    from uipath_integration.api_workflow import APIWorkflowManager

    wf = APIWorkflowManager(demo_mode=True)
    created  = await wf.create_workflow("UpdateCRM", definition)
    result   = await wf.execute_workflow(created["workflow_id"], params)
    status   = await wf.get_workflow_status(result["execution_id"])
"""

from __future__ import annotations

import asyncio
import logging
import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional

import httpx

logger = logging.getLogger("claimflow.uipath.api_workflow")

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

_DEFAULT_BASE_URL = "https://staging.uipath.com/hackathon26_964"
_API_VERSION = "v1"

_MAX_RETRIES = 3
_RETRY_BASE_DELAY_S = 1.0
_RETRY_BACKOFF_FACTOR = 2.0
_REQUEST_TIMEOUT_S = 30.0


class ExecutionStatus:
    """Possible workflow execution statuses."""

    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


# ---------------------------------------------------------------------------
# Pre-built workflow definitions for common integrations
# ---------------------------------------------------------------------------

CRM_UPDATE_WORKFLOW: Dict[str, Any] = {
    "name": "CRM_ClaimUpdate",
    "description": "Update policyholder CRM record with claim status and interactions",
    "version": "1.0.0",
    "steps": [
        {
            "id": "lookup",
            "action": "crm.lookup_policyholder",
            "input": {"policy_number": "{{params.policy_number}}"},
        },
        {
            "id": "update_status",
            "action": "crm.update_claim_status",
            "input": {
                "policyholder_id": "{{steps.lookup.policyholder_id}}",
                "claim_id": "{{params.claim_id}}",
                "status": "{{params.status}}",
                "notes": "{{params.notes}}",
            },
        },
        {
            "id": "log_interaction",
            "action": "crm.log_interaction",
            "input": {
                "policyholder_id": "{{steps.lookup.policyholder_id}}",
                "type": "claim_update",
                "summary": "{{params.summary}}",
            },
        },
    ],
}

PAYMENT_PROCESSING_WORKFLOW: Dict[str, Any] = {
    "name": "ProcessClaimPayment",
    "description": "Process claim settlement payment through the payment gateway",
    "version": "1.0.0",
    "steps": [
        {
            "id": "validate",
            "action": "payment.validate_amount",
            "input": {
                "claim_id": "{{params.claim_id}}",
                "amount": "{{params.amount}}",
                "currency": "{{params.currency}}",
            },
        },
        {
            "id": "authorize",
            "action": "payment.authorize",
            "input": {
                "amount": "{{params.amount}}",
                "payee": "{{params.payee_name}}",
                "method": "{{params.payment_method}}",
            },
        },
        {
            "id": "execute",
            "action": "payment.execute_transfer",
            "input": {
                "authorization_id": "{{steps.authorize.authorization_id}}",
                "account": "{{params.account_number}}",
            },
        },
        {
            "id": "confirm",
            "action": "payment.confirm",
            "input": {
                "transfer_id": "{{steps.execute.transfer_id}}",
            },
        },
    ],
}


# ---------------------------------------------------------------------------
# API Workflow Manager
# ---------------------------------------------------------------------------


class APIWorkflowManager:
    """
    Interface to UiPath API Workflows for CRM and payment integrations.

    Parameters
    ----------
    base_url : str, optional
        UiPath Automation Cloud URL.
    access_token : str, optional
        UiPath access token.
    tenant_id : str, optional
        UiPath tenant identifier.
    demo_mode : bool
        When *True*, all calls are simulated with mock data.
    max_retries : int
        Number of retry attempts for transient failures.
    """

    def __init__(
        self,
        base_url: str = _DEFAULT_BASE_URL,
        access_token: Optional[str] = None,
        tenant_id: Optional[str] = None,
        demo_mode: bool = True,
        max_retries: int = _MAX_RETRIES,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.access_token = access_token
        self.tenant_id = tenant_id
        self.demo_mode = demo_mode
        self.max_retries = max_retries

        # Demo-mode stores
        self._demo_workflows: Dict[str, Dict[str, Any]] = {}
        self._demo_executions: Dict[str, Dict[str, Any]] = {}

        self._client: Optional[httpx.AsyncClient] = None

        # Pre-register built-in mock workflows
        if self.demo_mode:
            self._register_builtin_workflows()

        logger.info(
            "APIWorkflowManager initialized [demo=%s, url=%s]",
            self.demo_mode,
            self.base_url,
        )

    # ------------------------------------------------------------------
    # HTTP helpers
    # ------------------------------------------------------------------

    async def _get_client(self) -> httpx.AsyncClient:
        """Return (and lazily create) an authenticated HTTP client."""
        if self._client is None or self._client.is_closed:
            headers: Dict[str, str] = {
                "Content-Type": "application/json",
                "Accept": "application/json",
                "X-UIPATH-TenantName": self.tenant_id or "",
            }
            if self.access_token:
                headers["Authorization"] = f"Bearer {self.access_token}"

            self._client = httpx.AsyncClient(
                base_url=f"{self.base_url}/{_API_VERSION}",
                headers=headers,
                timeout=_REQUEST_TIMEOUT_S,
            )
        return self._client

    async def _request(
        self,
        method: str,
        path: str,
        *,
        json: Optional[Dict[str, Any]] = None,
        params: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Execute an HTTP request with retry + exponential back-off."""
        client = await self._get_client()
        last_exc: Optional[Exception] = None

        for attempt in range(1, self.max_retries + 1):
            try:
                response = await client.request(
                    method, path, json=json, params=params
                )
                response.raise_for_status()
                return response.json()

            except httpx.HTTPStatusError as exc:
                status = exc.response.status_code
                if status == 429 or status >= 500:
                    delay = _RETRY_BASE_DELAY_S * (_RETRY_BACKOFF_FACTOR ** (attempt - 1))
                    logger.warning(
                        "Workflow API %s %s returned %d — retrying in %.1fs "
                        "(attempt %d/%d)",
                        method.upper(), path, status, delay, attempt, self.max_retries,
                    )
                    last_exc = exc
                    await asyncio.sleep(delay)
                else:
                    logger.error(
                        "Workflow API %s %s failed with %d: %s",
                        method.upper(), path, status, exc.response.text,
                    )
                    raise

            except httpx.RequestError as exc:
                delay = _RETRY_BASE_DELAY_S * (_RETRY_BACKOFF_FACTOR ** (attempt - 1))
                logger.warning(
                    "Workflow API connection error — retrying in %.1fs "
                    "(attempt %d/%d): %s",
                    delay, attempt, self.max_retries, exc,
                )
                last_exc = exc
                await asyncio.sleep(delay)

        raise RuntimeError(
            f"Workflow API failed after {self.max_retries} attempts: {last_exc}"
        ) from last_exc

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    async def create_workflow(
        self,
        name: str,
        definition: Dict[str, Any],
    ) -> Dict[str, Any]:
        """
        Create a new API Workflow on UiPath.

        Parameters
        ----------
        name : str
            Human-readable workflow name.
        definition : dict
            Workflow definition including steps, inputs, and outputs.

        Returns
        -------
        dict
            Created workflow record with ``workflow_id``.
        """
        logger.info("Creating API Workflow: %s", name)

        if self.demo_mode:
            return self._demo_create_workflow(name, definition)

        payload = {
            "name": name,
            "definition": definition,
            "metadata": {
                "project": "ClaimFlow AI",
                "createdAt": datetime.now().isoformat(),
            },
        }

        result = await self._request("POST", "/workflows", json=payload)
        logger.info("Workflow '%s' created: id=%s", name, result.get("id"))
        return result

    async def execute_workflow(
        self,
        workflow_id: str,
        params: Dict[str, Any],
    ) -> Dict[str, Any]:
        """
        Execute a workflow with the given parameters.

        Parameters
        ----------
        workflow_id : str
            Workflow identifier.
        params : dict
            Input parameters for the workflow execution.

        Returns
        -------
        dict
            Execution result including ``execution_id``, ``status``,
            and ``output``.
        """
        logger.info("Executing workflow %s", workflow_id)

        if self.demo_mode:
            return self._demo_execute_workflow(workflow_id, params)

        payload = {
            "parameters": params,
            "metadata": {
                "triggeredBy": "ClaimFlow AI",
                "timestamp": datetime.now().isoformat(),
            },
        }

        result = await self._request(
            "POST", f"/workflows/{workflow_id}/execute", json=payload
        )
        logger.info(
            "Workflow %s execution started: id=%s",
            workflow_id,
            result.get("executionId"),
        )
        return result

    async def get_workflow_status(
        self,
        execution_id: str,
    ) -> Dict[str, Any]:
        """
        Check the status of a workflow execution.

        Parameters
        ----------
        execution_id : str
            Execution identifier from :meth:`execute_workflow`.

        Returns
        -------
        dict
            Status record with ``status``, ``progress``, ``output``,
            and ``duration_ms``.
        """
        logger.debug("Checking workflow execution %s", execution_id)

        if self.demo_mode:
            return self._demo_get_workflow_status(execution_id)

        return await self._request("GET", f"/executions/{execution_id}")

    # ------------------------------------------------------------------
    # Convenience: pre-built integrations
    # ------------------------------------------------------------------

    async def update_crm(
        self,
        claim_id: str,
        policy_number: str,
        status: str,
        *,
        notes: str = "",
        summary: str = "",
    ) -> Dict[str, Any]:
        """
        Execute the built-in CRM update workflow.

        Parameters
        ----------
        claim_id : str
            Insurance claim identifier.
        policy_number : str
            Policyholder's policy number.
        status : str
            New claim status.
        notes : str, optional
            Free-text notes.
        summary : str, optional
            Interaction summary for CRM log.

        Returns
        -------
        dict
            Workflow execution result.
        """
        logger.info("Updating CRM for claim %s (status=%s)", claim_id, status)

        # Look up or create the CRM workflow
        wf_id = self._find_workflow_id("CRM_ClaimUpdate")
        if not wf_id:
            created = await self.create_workflow("CRM_ClaimUpdate", CRM_UPDATE_WORKFLOW)
            wf_id = created["workflow_id"]

        return await self.execute_workflow(
            wf_id,
            {
                "claim_id": claim_id,
                "policy_number": policy_number,
                "status": status,
                "notes": notes,
                "summary": summary or f"Claim {claim_id} updated to {status}",
            },
        )

    async def process_payment(
        self,
        claim_id: str,
        amount: float,
        payee_name: str,
        *,
        currency: str = "USD",
        payment_method: str = "ACH",
        account_number: str = "",
    ) -> Dict[str, Any]:
        """
        Execute the built-in payment processing workflow.

        Parameters
        ----------
        claim_id : str
            Insurance claim identifier.
        amount : float
            Settlement amount to pay.
        payee_name : str
            Name of the payment recipient.
        currency : str
            Currency code (default ``"USD"``).
        payment_method : str
            Payment method (default ``"ACH"``).
        account_number : str
            Destination account number.

        Returns
        -------
        dict
            Workflow execution result with payment confirmation.
        """
        logger.info(
            "Processing payment for claim %s: $%.2f to %s",
            claim_id, amount, payee_name,
        )

        wf_id = self._find_workflow_id("ProcessClaimPayment")
        if not wf_id:
            created = await self.create_workflow(
                "ProcessClaimPayment", PAYMENT_PROCESSING_WORKFLOW
            )
            wf_id = created["workflow_id"]

        return await self.execute_workflow(
            wf_id,
            {
                "claim_id": claim_id,
                "amount": amount,
                "payee_name": payee_name,
                "currency": currency,
                "payment_method": payment_method,
                "account_number": account_number,
            },
        )

    # ------------------------------------------------------------------
    # Cleanup
    # ------------------------------------------------------------------

    async def close(self) -> None:
        """Close the underlying HTTP client."""
        if self._client and not self._client.is_closed:
            await self._client.aclose()
            logger.debug("HTTP client closed")

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _find_workflow_id(self, name: str) -> Optional[str]:
        """Look up a workflow ID by name in the demo store."""
        for wf_id, wf in self._demo_workflows.items():
            if wf.get("name") == name:
                return wf_id
        return None

    # ------------------------------------------------------------------
    # Demo-mode implementations
    # ------------------------------------------------------------------

    def _register_builtin_workflows(self) -> None:
        """Pre-register built-in CRM and payment workflows."""
        for definition in [CRM_UPDATE_WORKFLOW, PAYMENT_PROCESSING_WORKFLOW]:
            self._demo_create_workflow(definition["name"], definition)
        logger.debug("[DEMO] Built-in workflows registered")

    def _demo_create_workflow(
        self, name: str, definition: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Simulate workflow creation."""
        workflow_id = f"WF-{uuid.uuid4().hex[:8].upper()}"
        step_count = len(definition.get("steps", []))

        record: Dict[str, Any] = {
            "workflow_id": workflow_id,
            "name": name,
            "description": definition.get("description", ""),
            "version": definition.get("version", "1.0.0"),
            "step_count": step_count,
            "status": "active",
            "createdAt": datetime.now().isoformat(),
            "definition": definition,
            "execution_count": 0,
        }

        self._demo_workflows[workflow_id] = record
        logger.info("[DEMO] Workflow '%s' created as %s (%d steps)", name, workflow_id, step_count)
        return record

    def _demo_execute_workflow(
        self, workflow_id: str, params: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Simulate workflow execution with realistic mock output."""
        workflow = self._demo_workflows.get(workflow_id)
        if not workflow:
            raise ValueError(f"[DEMO] Workflow {workflow_id} not found")

        execution_id = f"EXE-{uuid.uuid4().hex[:8].upper()}"
        workflow["execution_count"] += 1
        wf_name = workflow["name"]

        # Generate mock output based on workflow type
        if wf_name == "CRM_ClaimUpdate":
            output = self._mock_crm_output(params)
        elif wf_name == "ProcessClaimPayment":
            output = self._mock_payment_output(params)
        else:
            output = {
                "result": "success",
                "message": f"Workflow {wf_name} completed successfully",
                "params_received": list(params.keys()),
            }

        record: Dict[str, Any] = {
            "execution_id": execution_id,
            "workflow_id": workflow_id,
            "workflow_name": wf_name,
            "status": ExecutionStatus.COMPLETED,
            "progress": 100,
            "duration_ms": 850,
            "input_params": params,
            "output": output,
            "startedAt": datetime.now().isoformat(),
            "completedAt": datetime.now().isoformat(),
        }

        self._demo_executions[execution_id] = record
        logger.info(
            "[DEMO] Workflow %s (%s) executed: %s (%.0fms)",
            workflow_id, wf_name, execution_id, record["duration_ms"],
        )
        return record

    def _demo_get_workflow_status(
        self, execution_id: str
    ) -> Dict[str, Any]:
        """Simulate execution status check."""
        execution = self._demo_executions.get(execution_id)
        if not execution:
            return {
                "execution_id": execution_id,
                "status": ExecutionStatus.FAILED,
                "error": f"Execution {execution_id} not found",
            }
        return execution

    # ------------------------------------------------------------------
    # Mock output generators
    # ------------------------------------------------------------------

    @staticmethod
    def _mock_crm_output(params: Dict[str, Any]) -> Dict[str, Any]:
        """Generate realistic CRM update output."""
        return {
            "result": "success",
            "policyholder_id": f"CRM-{uuid.uuid4().hex[:6].upper()}",
            "claim_id": params.get("claim_id", "UNKNOWN"),
            "crm_status": params.get("status", "updated"),
            "interaction_logged": True,
            "interaction_id": f"INT-{uuid.uuid4().hex[:6].upper()}",
            "timestamp": datetime.now().isoformat(),
            "message": (
                f"CRM updated for claim {params.get('claim_id', 'UNKNOWN')}. "
                f"Status set to '{params.get('status', 'updated')}'. "
                f"Interaction logged."
            ),
        }

    @staticmethod
    def _mock_payment_output(params: Dict[str, Any]) -> Dict[str, Any]:
        """Generate realistic payment processing output."""
        amount = params.get("amount", 0)
        return {
            "result": "success",
            "payment_id": f"PAY-{uuid.uuid4().hex[:8].upper()}",
            "claim_id": params.get("claim_id", "UNKNOWN"),
            "amount": amount,
            "currency": params.get("currency", "USD"),
            "payee": params.get("payee_name", "Unknown"),
            "method": params.get("payment_method", "ACH"),
            "authorization_id": f"AUTH-{uuid.uuid4().hex[:6].upper()}",
            "transfer_id": f"TXN-{uuid.uuid4().hex[:8].upper()}",
            "status": "completed",
            "confirmation_code": f"CNF-{uuid.uuid4().hex[:10].upper()}",
            "estimated_arrival": "2–3 business days",
            "timestamp": datetime.now().isoformat(),
            "message": (
                f"Payment of ${amount:,.2f} processed for claim "
                f"{params.get('claim_id', 'UNKNOWN')}. "
                f"Funds will arrive in 2–3 business days."
            ),
        }
