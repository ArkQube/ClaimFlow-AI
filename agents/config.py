"""
ClaimFlow AI — Configuration Management
=========================================

Centralized configuration for all agents. Settings are loaded
from environment variables with sensible defaults.

Usage::

    from agents.config import get_config
    config = get_config()
    print(config.demo_mode)
"""

import logging
import os
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Optional

from dotenv import load_dotenv

load_dotenv()

logger = logging.getLogger("claimflow.config")


@dataclass
class Config:
    """
    Application-wide configuration loaded from environment variables.
    Uses plain dataclass to avoid external dependencies.
    """

    # -- General ---------------------------------------------------------------
    app_name: str = "ClaimFlow AI"
    demo_mode: bool = True
    log_level: str = "INFO"

    # -- OpenAI / LangChain ----------------------------------------------------
    openai_api_key: Optional[str] = None
    openai_model: str = "gpt-4o"
    openai_temperature: float = 0.1

    # -- Groq (free LLM tier) --------------------------------------------------
    groq_api_key: Optional[str] = None

    # -- UiPath ----------------------------------------------------------------
    uipath_url: Optional[str] = None
    uipath_access_token: Optional[str] = None
    uipath_tenant_id: Optional[str] = None

    # -- Fraud Detection thresholds -------------------------------------------
    fraud_threshold_high: float = 70.0
    fraud_threshold_medium: float = 30.0

    # -- Settlement ------------------------------------------------------------
    settlement_auto_approve_limit: float = 5000.0

    # -- CrewAI ----------------------------------------------------------------
    crewai_verbose: bool = False

    def __post_init__(self):
        """Load values from environment variables."""
        self.demo_mode = os.getenv("DEMO_MODE", "true").lower() in ("true", "1", "yes")
        self.log_level = os.getenv("LOG_LEVEL", "INFO")

        self.openai_api_key = os.getenv("OPENAI_API_KEY")
        self.openai_model = os.getenv("OPENAI_MODEL", "gpt-4o")
        self.groq_api_key = os.getenv("GROQ_API_KEY")

        self.uipath_url = os.getenv("UIPATH_URL")
        self.uipath_access_token = os.getenv("UIPATH_ACCESS_TOKEN")
        self.uipath_tenant_id = os.getenv("UIPATH_TENANT_ID")

        self.fraud_threshold_high = float(os.getenv("FRAUD_SCORE_THRESHOLD_HIGH", "70"))
        self.fraud_threshold_medium = float(os.getenv("FRAUD_SCORE_THRESHOLD_MEDIUM", "30"))
        self.settlement_auto_approve_limit = float(os.getenv("SETTLEMENT_AUTO_APPROVE_LIMIT", "5000"))

        # Auto-disable demo mode if API keys are present
        if (self.openai_api_key or self.groq_api_key) and os.getenv("DEMO_MODE") is None:
            self.demo_mode = False

    @property
    def is_real_mode(self) -> bool:
        """Return True when we have valid API keys and demo_mode is off."""
        return not self.demo_mode and bool(self.openai_api_key or self.groq_api_key)


@lru_cache(maxsize=1)
def get_config() -> Config:
    """Return (and cache) the singleton Config instance."""
    config = Config()

    # Configure logging
    level = getattr(logging, config.log_level.upper(), logging.INFO)
    logging.basicConfig(
        format="%(asctime)s | %(name)-30s | %(levelname)-7s | %(message)s",
        level=level,
        force=True,
    )

    logger.info(
        "ClaimFlow AI config loaded [demo=%s, model=%s]",
        config.demo_mode,
        config.openai_model,
    )
    return config


# Convenience alias
settings = get_config()
