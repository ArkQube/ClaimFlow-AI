"""
ClaimFlow AI — UiPath Integration Package
============================================

Provides Python bindings for UiPath Automation Cloud services:

- **MaestroCaseManager** — Maestro Case API for case lifecycle management
- **AgentDeployer**      — Agent Builder API for deploying coded agents
- **APIWorkflowManager** — API Workflows for CRM/payment integrations

All modules support a ``demo_mode`` flag that simulates API calls
with realistic responses so the system can be demonstrated without
live UiPath credentials.

Usage::

    from uipath_integration import MaestroCaseManager, AgentDeployer, APIWorkflowManager

    maestro = MaestroCaseManager(demo_mode=True)
    deployer = AgentDeployer(demo_mode=True)
    workflows = APIWorkflowManager(demo_mode=True)
"""

from uipath_integration.maestro_case import MaestroCaseManager
from uipath_integration.agent_builder import AgentDeployer
from uipath_integration.api_workflow import APIWorkflowManager

__all__ = [
    "MaestroCaseManager",
    "AgentDeployer",
    "APIWorkflowManager",
]
