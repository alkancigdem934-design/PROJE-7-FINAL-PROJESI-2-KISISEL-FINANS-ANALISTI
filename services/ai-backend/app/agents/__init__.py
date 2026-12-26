"""Runtime agent specifications and runner exports for all 7 finance agents."""

from app.agents.analysis import ANALYSIS_SPEC, run_analysis_agent
from app.agents.categorization import CATEGORIZATION_SPEC, run_categorization_agent
from app.agents.critic import CRITIC_SPEC, run_critic_agent, run_deterministic_pre_critic
from app.agents.extraction import EXTRACTION_SPEC, run_extraction_agent
from app.agents.report import REPORT_SPEC, run_report_agent
from app.agents.risk import RISK_SPEC, run_risk_agent
from app.agents.savings import SAVINGS_SPEC, run_savings_agent
from app.agents.spec import AgentSpec

ALL_AGENT_SPECS: tuple[AgentSpec, ...] = (
    EXTRACTION_SPEC,
    CATEGORIZATION_SPEC,
    ANALYSIS_SPEC,
    RISK_SPEC,
    SAVINGS_SPEC,
    CRITIC_SPEC,
    REPORT_SPEC,
)

__all__ = [
    "ALL_AGENT_SPECS",
    "ANALYSIS_SPEC",
    "CATEGORIZATION_SPEC",
    "CRITIC_SPEC",
    "EXTRACTION_SPEC",
    "REPORT_SPEC",
    "RISK_SPEC",
    "SAVINGS_SPEC",
    "AgentSpec",
    "run_analysis_agent",
    "run_categorization_agent",
    "run_critic_agent",
    "run_deterministic_pre_critic",
    "run_extraction_agent",
    "run_report_agent",
    "run_risk_agent",
    "run_savings_agent",
]
