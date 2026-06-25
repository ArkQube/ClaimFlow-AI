"""
ClaimFlow AI — UiPath Agent Builder Integration
=================================================
Deploy, monitor, and invoke agents on UiPath Agent Builder.

Agent Builder lets you create and host AI agents directly on the
UiPath Automation Cloud.  This module wraps the Agent Builder
management API so ClaimFlow AI agents can be:

1. **Deployed** — pushed to UiPath as coded agents.
2. **Monitored** — health-checked via a simple status call.
3. **Triggered** — invoked remotely with structured input data.

All operations include demo mode for offline demonstration.

Usage::

    from uipath_integration.agent_builder import AgentDeployer

    deployer = AgentDeployer(demo_mode=True)
    result  = await deployer.deploy_agent("FraudDetection", config)
    status  = await deployer.get_agent_status(result["agent_id"])
    output  = await deployer.trigger_agent(result["agent_id"], input_data)
"""

from __future__ import annotations

import asyncio
import logging
import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional

import httpx

logger = logging.getLogger("claimflow.uipath.agent_builder")

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

_DEFAULT_BASE_URL = "https://staging.uipath.com/hackathon26_964"
_API_VERSION = "v1"

_MAX_RETRIES = 3
_RETRY_BASE_DELAY_S = 1.0
_RETRY_BACKOFF_FACTOR = 2.0
_REQUEST_TIMEOUT_S = 60.0  # deployments can be slow


# ---------------------------------------------------------------------------
# Agent health states
# ---------------------------------------------------------------------------

class AgentHealth:
    """Possible agent health states returned by status checks."""

    HEALTHY = "healthy"
    DEGRADED = "degraded"
    UNHEALTHY = "unhealthy"
    DEPLOYING = "deploying"
    NOT_FOUND = "not_found"


# ---------------------------------------------------------------------------
# Agent Deployer
# ---------------------------------------------------------------------------


class AgentDeployer:
    """
    Interface to the UiPath Agent Builder API.

    Manages the full lifecycle of AI agents on UiPath including
    deployment, health monitoring, and remote invocation.

    Parameters
    ----------
    base_url : str, optional
        UiPath Automation Cloud URL.
    access_token : str, optional
        UiPath OAuth2 / PAT access token.
    tenant_id : str, optional
        UiPath tenant identifier.
    demo_mode : bool
        When *True*, all API calls are simulated locally.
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

        # Demo-mode stores
        self._demo_agents: Dict[str, Dict[str, Any]] = {}
        self._demo_invocations: List[Dict[str, Any]] = []

        self._client: Optional[httpx.AsyncClient] = None

        logger.info(
            "AgentDeployer initialized [demo=%s, url=%s]",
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
        """Execute an HTTP request with retry logic."""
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
                        "Agent Builder API %s %s returned %d — retrying in %.1fs "
                        "(attempt %d/%d)",
                        method.upper(), path, status, delay, attempt, self.max_retries,
                    )
                    last_exc = exc
                    await asyncio.sleep(delay)
                else:
                    logger.error(
                        "Agent Builder API %s %s failed with %d: %s",
                        method.upper(), path, status, exc.response.text,
                    )
                    raise

            except httpx.RequestError as exc:
                delay = _RETRY_BASE_DELAY_S * (_RETRY_BACKOFF_FACTOR ** (attempt - 1))
                logger.warning(
                    "Agent Builder API connection error — retrying in %.1fs "
                    "(attempt %d/%d): %s",
                    delay, attempt, self.max_retries, exc,
                )
                last_exc = exc
                await asyncio.sleep(delay)

        raise RuntimeError(
            f"Agent Builder API failed after {self.max_retries} attempts: {last_exc}"
        ) from last_exc

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    async def deploy_agent(
        self,
        agent_name: str,
        agent_config: Dict[str, Any],
    ) -> Dict[str, Any]:
        """
        Deploy (or update) a coded agent to UiPath Agent Builder.

        Parameters
        ----------
        agent_name : str
            Human-readable agent name, e.g. ``"FraudDetectionAgent"``.
        agent_config : dict
            Configuration payload including:
            - ``agent_type``: ``"langchain"`` | ``"crewai"`` | ``"uipath_coded"``
            - ``entry_point``: Module path to the agent class.
            - ``environment``: Dict of environment variables.
            - ``resources``: CPU/memory resource limits (optional).

        Returns
        -------
        dict
            Deployment result with ``agent_id``, ``status``, and
            ``endpoint`` fields.
        """
        logger.info("Deploying agent '%s' to Agent Builder", agent_name)

        if self.demo_mode:
            return self._demo_deploy_agent(agent_name, agent_config)

        payload = {
            "name": agent_name,
            "type": agent_config.get("agent_type", "uipath_coded"),
            "entryPoint": agent_config.get("entry_point", ""),
            "environment": agent_config.get("environment", {}),
            "resources": agent_config.get("resources", {}),
            "metadata": {
                "project": "ClaimFlow AI",
                "version": "1.0.0",
                "deployedAt": datetime.now().isoformat(),
            },
        }

        result = await self._request("POST", "/agents", json=payload)
        logger.info(
            "Agent '%s' deployed: id=%s, status=%s",
            agent_name,
            result.get("id"),
            result.get("status"),
        )
        return result

    async def get_agent_status(self, agent_id: str) -> Dict[str, Any]:
        """
        Check the health and status of a deployed agent.

        Parameters
        ----------
        agent_id : str
            Agent identifier returned by :meth:`deploy_agent`.

        Returns
        -------
        dict
            Status record with ``health``, ``uptime``, ``last_invoked``,
            and ``invocation_count`` fields.
        """
        logger.debug("Checking status of agent %s", agent_id)

        if self.demo_mode:
            return self._demo_get_agent_status(agent_id)

        return await self._request("GET", f"/agents/{agent_id}/status")

    async def trigger_agent(
        self,
        agent_id: str,
        input_data: Dict[str, Any],
    ) -> Dict[str, Any]:
        """
        Invoke a deployed agent with input data.

        The agent runs asynchronously on UiPath Automation Cloud
        and the result is returned when the execution completes.

        Parameters
        ----------
        agent_id : str
            Agent identifier.
        input_data : dict
            Structured input for the agent.

        Returns
        -------
        dict
            Execution result including ``invocation_id``, ``status``,
            ``output``, and ``duration_ms``.
        """
        logger.info("Triggering agent %s", agent_id)

        if self.demo_mode:
            return self._demo_trigger_agent(agent_id, input_data)

        payload = {
            "input": input_data,
            "metadata": {
                "triggeredBy": "ClaimFlow AI Orchestrator",
                "timestamp": datetime.now().isoformat(),
            },
        }

        result = await self._request("POST", f"/agents/{agent_id}/invoke", json=payload)
        logger.info(
            "Agent %s invocation complete: id=%s, status=%s, duration=%dms",
            agent_id,
            result.get("invocationId"),
            result.get("status"),
            result.get("durationMs", 0),
        )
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

    _DEMO_AGENT_DESCRIPTIONS: Dict[str, str] = {
        "FraudDetectionAgent": "LangChain + GPT-4o fraud pattern analyser",
        "TriageAgent": "Rule-based claim triage and classification engine",
        "ComplianceCheckAgent": "Regulatory compliance verification agent",
        "CommunicationAgent": "CrewAI-powered customer communication agent",
    }

    def _demo_deploy_agent(
        self, agent_name: str, agent_config: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Simulate agent deployment."""
        agent_id = f"AGT-{uuid.uuid4().hex[:8].upper()}"
        agent_type = agent_config.get("agent_type", "uipath_coded")

        record: Dict[str, Any] = {
            "agent_id": agent_id,
            "name": agent_name,
            "type": agent_type,
            "status": "deployed",
            "health": AgentHealth.HEALTHY,
            "endpoint": f"{self.base_url}/agents/{agent_id}/invoke",
            "description": self._DEMO_AGENT_DESCRIPTIONS.get(
                agent_name, f"ClaimFlow AI agent: {agent_name}"
            ),
            "deployedAt": datetime.now().isoformat(),
            "config": agent_config,
            "invocation_count": 0,
        }

        self._demo_agents[agent_id] = record
        logger.info(
            "[DEMO] Agent '%s' deployed as %s (type=%s)",
            agent_name, agent_id, agent_type,
        )
        return record

    def _demo_get_agent_status(self, agent_id: str) -> Dict[str, Any]:
        """Simulate agent status check."""
        agent = self._demo_agents.get(agent_id)
        if not agent:
            return {
                "agent_id": agent_id,
                "health": AgentHealth.NOT_FOUND,
                "message": f"Agent {agent_id} not found",
            }

        return {
            "agent_id": agent_id,
            "name": agent["name"],
            "health": AgentHealth.HEALTHY,
            "status": "running",
            "uptime_seconds": 3600,
            "last_invoked": datetime.now().isoformat(),
            "invocation_count": agent["invocation_count"],
            "memory_mb": 256,
            "cpu_percent": 5.2,
        }

    def _demo_trigger_agent(
        self, agent_id: str, input_data: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Simulate agent invocation."""
        agent = self._demo_agents.get(agent_id)
        if not agent:
            raise ValueError(f"[DEMO] Agent {agent_id} not found")

        invocation_id = f"INV-{uuid.uuid4().hex[:8].upper()}"
        agent["invocation_count"] += 1

        result: Dict[str, Any] = {
            "invocation_id": invocation_id,
            "agent_id": agent_id,
            "agent_name": agent["name"],
            "status": "completed",
            "duration_ms": 1250,
            "input_summary": {
                k: str(v)[:80] for k, v in list(input_data.items())[:5]
            },
            "output": {
                "result": "processed",
                "agent": agent["name"],
                "message": f"Agent {agent['name']} processed input successfully",
            },
            "triggeredAt": datetime.now().isoformat(),
        }

        self._demo_invocations.append(result)
        logger.info(
            "[DEMO] Agent %s (%s) invoked: %s (%.0fms)",
            agent_id, agent["name"], invocation_id, result["duration_ms"],
        )
        return result
