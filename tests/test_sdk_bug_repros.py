"""Executable reproductions of genuine, original OpenMinion 0.1.27 SDK bugs.

Each test here documents a reproducible behavior in openminion==0.1.27 that we
report (with root-cause analysis and tested patches) in BUG_REPORTS_AND_FIXES.md.
"""

from __future__ import annotations

import sys

import pytest
from openminion.api.agent import Agent, AgentOutputValidationError, _extract_json_object
from openminion.base.config import OpenMinionConfig
from openminion.base.config.action_policy import map_action_policy_mode
from pydantic import BaseModel


class _TargetVerdict(BaseModel):
    status: str
    score: int


def test_issue_1168_extract_json_object_stops_at_first_non_matching_dict() -> None:
    """Repro #1168: Agent._coerce_output fails when prose contains an earlier JSON object.

    OpenMinion prepends `<agent_name>: ` to replies, forcing Agent(output_type=BaseModel)
    through `_extract_json_object(text)`. Because `_extract_json_object` only returns the
    FIRST balanced JSON object in `text`, any illustrative JSON snippet earlier in the
    reply causes `AgentOutputValidationError` even when a valid target JSON object appears
    immediately afterward.
    """
    prose_reply = (
        'minionprobe: Inspected config {"provider": "openai"}.\n'
        'Final verdict: {"status": "healthy", "score": 98}'
    )
    assert _extract_json_object(prose_reply) == '{"provider": "openai"}'

    agent = Agent(output_type=_TargetVerdict)
    with pytest.raises(AgentOutputValidationError):
        agent._coerce_output(prose_reply)


def test_issue_1189_invalid_action_policy_mode_silently_coerced_inconsistently() -> None:
    """Repro #1189: Invalid action_policy.mode is silently swallowed with inconsistent fallbacks.

    `OpenMinionConfig.from_dict({'action_policy': {'mode': 'yolo'}})` does not raise a
    ValueError; instead it silently coerces the unknown mode to 'auto' (enforce_safe),
    whereas `map_action_policy_mode('yolo')` falls back to 'enforce'.
    """
    cfg = OpenMinionConfig.from_dict({"action_policy": {"mode": "yolo"}})
    assert cfg.action_policy.mode == "auto"
    assert map_action_policy_mode("yolo") == "enforce"


@pytest.mark.skipif(
    sys.version_info < (3, 14),
    reason="PEP 649 deferred annotations are default on Python 3.14+",
)
def test_issue_1188_tool_decorator_pep649_return_annotation_crash_on_py314() -> None:
    """Repro #1188: @openminion.tool crashes on Python 3.14 with TYPE_CHECKING return annotations."""
    from openminion import tool

    namespace = {"tool": tool}
    code = (
        "import typing\n"
        "if typing.TYPE_CHECKING:\n"
        "    class OnlyForTypeCheck: pass\n"
        "@tool(min_scope='READ_ONLY', idempotent=True)\n"
        "def sample_tool(query: str) -> OnlyForTypeCheck:\n"
        "    return {'q': query}\n"
    )
    with pytest.raises(NameError, match="OnlyForTypeCheck"):
        exec(compile(code, "<repro>", "exec", dont_inherit=True), namespace)
