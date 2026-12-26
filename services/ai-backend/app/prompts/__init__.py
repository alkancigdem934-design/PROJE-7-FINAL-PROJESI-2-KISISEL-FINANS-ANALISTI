"""Versioned prompt templates and PromptManager exports."""

from app.prompts.analysis import ANALYSIS_PROMPT
from app.prompts.base import COMMON_SYSTEM_PROMPT, PromptTemplate
from app.prompts.categorization import CATEGORIZATION_PROMPT
from app.prompts.critic import CRITIC_PROMPT
from app.prompts.extraction import EXTRACTION_PROMPT
from app.prompts.manager import (
    DEFAULT_PROMPT_MANAGER,
    PromptManager,
    RenderedPrompt,
    sanitize_untrusted_text,
    wrap_untrusted_input,
)
from app.prompts.report import REPORT_PROMPT
from app.prompts.risk import RISK_PROMPT
from app.prompts.savings import SAVINGS_PROMPT

__all__ = [
    "ANALYSIS_PROMPT",
    "CATEGORIZATION_PROMPT",
    "COMMON_SYSTEM_PROMPT",
    "CRITIC_PROMPT",
    "DEFAULT_PROMPT_MANAGER",
    "EXTRACTION_PROMPT",
    "REPORT_PROMPT",
    "RISK_PROMPT",
    "SAVINGS_PROMPT",
    "PromptManager",
    "PromptTemplate",
    "RenderedPrompt",
    "sanitize_untrusted_text",
    "wrap_untrusted_input",
]
