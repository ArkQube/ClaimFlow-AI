"""
ClaimFlow AI — UiPath Maestro Case Integration
================================================
Connects to UiPath Automation Cloud to manage cases
through the Maestro Case API.

Endpoint: https://staging.uipath.com/hackathon26_964/

This module provides a production-quality interface to the
Maestro Case API with:

- Full case lifecycle management (create → transition → close)
- Human-in-the-loop task assignment
- OAuth2 / access-token authentication
- Configurable retry logic with exponential back-off
- Demo mode that simulates all API calls locally
- Comprehensive structured logging

Usage::

    from uipath_integration.maestro_case import MaestroCaseManager

    # Demo mode — no credentials required
    manager = MaestroCaseManager(demo_mode=True)
    case = await manager.create_case(claim_data)

    # Live mode
    manager = MaestroCaseManager(
        base_url="https://staging.uipath.com/hackathon26_964",
        access_token="<token>",
        tenant_id="<tenant>",
    )
"""

from __future__ import annotations

import asyncio
import logging
import uuid
from datetime import datetime, timedelta
from enum import Enum
from typing import Any, Dict, List, Optional

import httpx

from agents.models import CaseStage, ClaimData

logger = logging.getLogger("claimflow.uipath.maestro")

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

_DEFAULT_BASE_URL = "https://staging.uipath.com/hackathon26_964"
_API_VERSION = "v1"

_MAX_RETRIES = 3
_RETRY_BASE_DELAY_S = 1.0
_RETRY_BACKOFF_FACTOR = 2.0
_REQUEST_TIMEOUT_S = 30.0


class CaseStatus(str, Enum):
    """Allowed case statuses in Maestro."""

    OPEN = "open"
    IN_PROGRESS = "in_progress"
    PENDING_REVIEW = "pending_review"
    ESCALATED = "escalated"
    CLOSED = "closed"


class TaskType(str, Enum):
    """Types of human-review tasks that can be assigned."""

    FRAUD_INVESTIGATION = "fraud_investigation"
    ADJUSTER_REVIEW = "adjuster_review"
    COMPLIANCE_REVIEW = "compliance_review"
    MANAGER_APPROVAL = "manager_approval"
    DOCUMENT_VERIFICATION = "document_verification"


# ---------------------------------------------------------------------------
# Maestro Case Manager
# ---------------------------------------------------------------------------


class MaestroCaseManager:
    """
    Interface to the UiPath Maestro Case API.

    Manages the full lifecycle of insurance-claim cases including
    creation, stage transitions, human-task assignment, querying,
    and closure.

    Parameters
    ----------
    base_url : str, optional
        Maestro Case API base URL.
    access_token : str, optional
        UiPath OAuth2 / PAT access token.
    tenant_id : str, optional
        UiPath tenant identifier.
    demo_mode : bool
        When *True* (the default), all API calls are simulated locally
        with deterministic mock data so the system can be demoed
        without live UiPath credentials.
    max_retries : int
        Number of retry attempts for transient API failures.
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

        # In-memory store for demo mode
        self._demo_cases: Dict[str, Dict[str, Any]] = {}
        self._demo_tasks: Dict[str, Dict[str, Any]] = {}

        # Lazy HTTP client (created on first live call)
        self._client: Optional[httpx.AsyncClient] = None

        logger.info(
            "MaestroCaseManager initialized [demo=%s, url=%s]",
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
        """
        Execute an HTTP request with retry logic.

        Retries on 429 (rate-limit) and 5xx errors with exponential
        back-off.

        Raises
        ------
        httpx.HTTPStatusError
            When the API returns an unrecoverable error.
        """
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
                        "Maestro API %s %s returned %d — retrying in %.1fs "
                        "(attempt %d/%d)",
                        method.upper(),
                        path,
                        status,
                        delay,
                        attempt,
                        self.max_retries,
                    )
                    last_exc = exc
                    await asyncio.sleep(delay)
                else:
                    logger.error(
                        "Maestro API %s %s failed with %d: %s",
                        method.upper(),
                        path,
                        status,
                        exc.response.text,
                    )
                    raise

            except httpx.RequestError as exc:
                delay = _RETRY_BASE_DELAY_S * (_RETRY_BACKOFF_FACTOR ** (attempt - 1))
                logger.warning(
                    "Maestro API connection error on %s %s — retrying in %.1fs "
                    "(attempt %d/%d): %s",
                    method.upper(),
                    path,
                    delay,
                    attempt,
                    self.max_retries,
                    exc,
                )
                last_exc = exc
                await asyncio.sleep(delay)

        # All retries exhausted
        raise RuntimeError(
            f"Maestro API request failed after {self.max_retries} attempts: {last_exc}"
        ) from last_exc

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    async def create_case(self, claim_data: ClaimData) -> Dict[str, Any]:
        """
        Create a new case in UiPath Maestro.

        Parameters
        ----------
        claim_data : ClaimData
            The insurance claim to track.

        Returns
        -------
        dict
            The created case record including its Maestro ``case_id``.
        """
        logger.info("Creating Maestro case for claim %s", claim_data.claim_id)

        if self.demo_mode:
            return self._demo_create_case(claim_data)

        payload = {
            "title": f"Insurance Claim — {claim_data.claim_id}",
            "description": claim_data.description,
            "priority": "normal",
            "stage": CaseStage.INTAKE.value,
            "customFields": {
                "claim_id": claim_data.claim_id,
                "claimant_name": claim_data.claimant_name,
                "claim_type": claim_data.claim_type.value,
                "amount": claim_data.amount,
                "policy_number": claim_data.policy_number or "",
                "incident_date": str(claim_data.incident_date or ""),
            },
        }

        result = await self._request("POST", "/cases", json=payload)
        logger.info(
            "Maestro case created: %s → %s",
            claim_data.claim_id,
            result.get("id"),
        )
        return result

    async def update_stage(
        self,
        case_id: str,
        stage: str,
        *,
        notes: str = "",
    ) -> Dict[str, Any]:
        """
        Transition a case to the next stage in the Maestro lifecycle.

        Parameters
        ----------
        case_id : str
            Maestro case identifier.
        stage : str
            Target stage (one of :class:`CaseStage` values).
        notes : str, optional
            Reason for the transition.

        Returns
        -------
        dict
            Updated case record.
        """
        logger.info("Transitioning case %s → stage %s", case_id, stage)

        if self.demo_mode:
            return self._demo_update_stage(case_id, stage, notes)

        payload = {
            "stage": stage,
            "notes": notes,
            "transitionedAt": datetime.now().isoformat(),
        }
        result = await self._request("PATCH", f"/cases/{case_id}", json=payload)
        logger.info("Case %s transitioned to %s", case_id, stage)
        return result

    async def assign_task(
        self,
        case_id: str,
        task_type: str,
        assignee: str,
        *,
        description: str = "",
        due_hours: int = 24,
    ) -> Dict[str, Any]:
        """
        Create a human-review task and assign it to a user or queue.

        Parameters
        ----------
        case_id : str
            Maestro case identifier.
        task_type : str
            Category of task (see :class:`TaskType`).
        assignee : str
            User email or queue name to assign the task to.
        description : str, optional
            Task description / instructions.
        due_hours : int
            Number of hours until the task is due.

        Returns
        -------
        dict
            Created task record.
        """
        logger.info(
            "Assigning %s task for case %s to %s", task_type, case_id, assignee
        )

        if self.demo_mode:
            return self._demo_assign_task(
                case_id, task_type, assignee, description, due_hours
            )

        payload = {
            "caseId": case_id,
            "taskType": task_type,
            "assignee": assignee,
            "description": description or f"{task_type} review required",
            "dueDate": (
                datetime.now() + timedelta(hours=due_hours)
            ).isoformat(),
        }

        result = await self._request("POST", f"/cases/{case_id}/tasks", json=payload)
        logger.info(
            "Task %s created for case %s (due in %dh)",
            result.get("id"),
            case_id,
            due_hours,
        )
        return result

    async def get_case(self, case_id: str) -> Dict[str, Any]:
        """
        Retrieve the full details of a Maestro case.

        Parameters
        ----------
        case_id : str
            Maestro case identifier.

        Returns
        -------
        dict
            Case record with all custom fields and audit history.

        Raises
        ------
        ValueError
            If the case is not found (demo mode).
        """
        logger.debug("Fetching case %s", case_id)

        if self.demo_mode:
            return self._demo_get_case(case_id)

        return await self._request("GET", f"/cases/{case_id}")

    async def list_cases(
        self,
        status: Optional[str] = None,
        *,
        limit: int = 50,
        offset: int = 0,
    ) -> Dict[str, Any]:
        """
        List cases, optionally filtered by status.

        Parameters
        ----------
        status : str, optional
            Filter by case status (see :class:`CaseStatus`).
        limit : int
            Maximum number of cases to return.
        offset : int
            Pagination offset.

        Returns
        -------
        dict
            ``{ "cases": [...], "total": int }``
        """
        logger.debug("Listing cases (status=%s, limit=%d)", status, limit)

        if self.demo_mode:
            return self._demo_list_cases(status, limit, offset)

        params: Dict[str, Any] = {"limit": limit, "offset": offset}
        if status:
            params["status"] = status

        return await self._request("GET", "/cases", params=params)

    async def close_case(
        self,
        case_id: str,
        resolution: str,
        *,
        resolution_notes: str = "",
    ) -> Dict[str, Any]:
        """
        Close a Maestro case with a resolution.

        Parameters
        ----------
        case_id : str
            Maestro case identifier.
        resolution : str
            Resolution type, e.g. ``"approved"``, ``"denied"``,
            ``"withdrawn"``.
        resolution_notes : str, optional
            Free-text notes explaining the resolution.

        Returns
        -------
        dict
            The closed case record.
        """
        logger.info("Closing case %s with resolution: %s", case_id, resolution)

        if self.demo_mode:
            return self._demo_close_case(case_id, resolution, resolution_notes)

        payload = {
            "status": CaseStatus.CLOSED.value,
            "stage": CaseStage.CLOSED.value,
            "resolution": resolution,
            "resolutionNotes": resolution_notes,
            "closedAt": datetime.now().isoformat(),
        }

        result = await self._request("PATCH", f"/cases/{case_id}", json=payload)
        logger.info("Case %s closed (resolution=%s)", case_id, resolution)
        return result

    # ------------------------------------------------------------------
    # Cleanup
    # ------------------------------------------------------------------

    async def close(self) -> None:
        """Close the underlying HTTP client."""
        if self._client and not self._client.is_closed:
            await self._client.aclose()
            logger.debug("HTTP client closed")

    # ------------------------------------------------------------------
    # Demo-mode implementations
    # ------------------------------------------------------------------

    def _demo_create_case(self, claim_data: ClaimData) -> Dict[str, Any]:
        """Simulate case creation."""
        case_id = f"CASE-{uuid.uuid4().hex[:8].upper()}"
        case_record: Dict[str, Any] = {
            "id": case_id,
            "title": f"Insurance Claim — {claim_data.claim_id}",
            "status": CaseStatus.OPEN.value,
            "stage": CaseStage.INTAKE.value,
            "priority": "normal",
            "createdAt": datetime.now().isoformat(),
            "updatedAt": datetime.now().isoformat(),
            "customFields": {
                "claim_id": claim_data.claim_id,
                "claimant_name": claim_data.claimant_name,
                "claim_type": claim_data.claim_type.value,
                "amount": claim_data.amount,
                "policy_number": claim_data.policy_number or "",
            },
            "auditTrail": [
                {
                    "action": "CASE_CREATED",
                    "timestamp": datetime.now().isoformat(),
                    "actor": "ClaimFlow AI",
                    "details": f"Case created for claim {claim_data.claim_id}",
                }
            ],
            "tasks": [],
        }
        self._demo_cases[case_id] = case_record
        logger.info("[DEMO] Case created: %s for claim %s", case_id, claim_data.claim_id)
        return case_record

    def _demo_update_stage(
        self, case_id: str, stage: str, notes: str
    ) -> Dict[str, Any]:
        """Simulate a stage transition."""
        case = self._demo_cases.get(case_id)
        if not case:
            raise ValueError(f"[DEMO] Case {case_id} not found")

        old_stage = case["stage"]
        case["stage"] = stage
        case["status"] = CaseStatus.IN_PROGRESS.value
        case["updatedAt"] = datetime.now().isoformat()
        case["auditTrail"].append(
            {
                "action": "STAGE_TRANSITION",
                "timestamp": datetime.now().isoformat(),
                "actor": "ClaimFlow AI",
                "details": f"{old_stage} → {stage}. {notes}",
            }
        )
        logger.info("[DEMO] Case %s: %s → %s", case_id, old_stage, stage)
        return case

    def _demo_assign_task(
        self,
        case_id: str,
        task_type: str,
        assignee: str,
        description: str,
        due_hours: int,
    ) -> Dict[str, Any]:
        """Simulate task assignment."""
        case = self._demo_cases.get(case_id)
        if not case:
            raise ValueError(f"[DEMO] Case {case_id} not found")

        task_id = f"TASK-{uuid.uuid4().hex[:8].upper()}"
        task: Dict[str, Any] = {
            "id": task_id,
            "caseId": case_id,
            "taskType": task_type,
            "assignee": assignee,
            "description": description or f"{task_type} review required",
            "status": "pending",
            "createdAt": datetime.now().isoformat(),
            "dueDate": (datetime.now() + timedelta(hours=due_hours)).isoformat(),
        }

        self._demo_tasks[task_id] = task
        case["tasks"].append(task_id)
        case["status"] = CaseStatus.PENDING_REVIEW.value
        case["auditTrail"].append(
            {
                "action": "TASK_ASSIGNED",
                "timestamp": datetime.now().isoformat(),
                "actor": "ClaimFlow AI",
                "details": f"Task {task_id} ({task_type}) assigned to {assignee}",
            }
        )

        logger.info(
            "[DEMO] Task %s (%s) assigned to %s for case %s",
            task_id,
            task_type,
            assignee,
            case_id,
        )
        return task

    def _demo_get_case(self, case_id: str) -> Dict[str, Any]:
        """Simulate case retrieval."""
        case = self._demo_cases.get(case_id)
        if not case:
            raise ValueError(f"[DEMO] Case {case_id} not found")
        return case

    def _demo_list_cases(
        self, status: Optional[str], limit: int, offset: int
    ) -> Dict[str, Any]:
        """Simulate case listing with optional status filter."""
        all_cases = list(self._demo_cases.values())
        if status:
            all_cases = [c for c in all_cases if c["status"] == status]
        paginated = all_cases[offset : offset + limit]
        return {"cases": paginated, "total": len(all_cases)}

    def _demo_close_case(
        self, case_id: str, resolution: str, notes: str
    ) -> Dict[str, Any]:
        """Simulate case closure."""
        case = self._demo_cases.get(case_id)
        if not case:
            raise ValueError(f"[DEMO] Case {case_id} not found")

        case["status"] = CaseStatus.CLOSED.value
        case["stage"] = CaseStage.CLOSED.value
        case["resolution"] = resolution
        case["resolutionNotes"] = notes
        case["closedAt"] = datetime.now().isoformat()
        case["updatedAt"] = datetime.now().isoformat()
        case["auditTrail"].append(
            {
                "action": "CASE_CLOSED",
                "timestamp": datetime.now().isoformat(),
                "actor": "ClaimFlow AI",
                "details": f"Closed with resolution: {resolution}. {notes}",
            }
        )

        logger.info("[DEMO] Case %s closed (resolution=%s)", case_id, resolution)
        return case
