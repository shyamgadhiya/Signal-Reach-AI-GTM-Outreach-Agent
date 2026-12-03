"""Configuration modules for gtm_agent."""

from gtm_agent.config.agents_config import (
    AGENT_CONFIGS,
    EMAIL_STYLES,
    TARGET_CONTACT_PERSONAS,
    AgentConfig,
    get_agent_config,
    resolve_email_style_instructions,
)
from gtm_agent.config.settings import Settings, configure_langsmith, configure_logging, get_settings

__all__ = [
    "AGENT_CONFIGS",
    "AgentConfig",
    "EMAIL_STYLES",
    "Settings",
    "TARGET_CONTACT_PERSONAS",
    "configure_langsmith",
    "configure_logging",
    "get_agent_config",
    "get_settings",
    "resolve_email_style_instructions",
]
