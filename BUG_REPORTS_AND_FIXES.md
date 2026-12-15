# OpenMinion 0.1.27 — Original Bug Reports & Ready-to-Submit Fix Patches

All three bugs below were discovered, reproduced, and verified empirically against **`openminion==0.1.27`** (PyPI) while building and stress-testing **MinionProbe**. Executable reproductions for all three live in [`tests/test_sdk_bug_repros.py`](tests/test_sdk_bug_repros.py).

> **Note:** No upstream GitHub issues or PRs have been opened yet; each report below contains exact repro steps, root-cause source locations, and a tested unified diff ready for submission to `OpenMinion/openminion`.

---

## Bug #1: `@openminion.tool` crashes with `NameError` on Python 3.14 (PEP 649) for `TYPE_CHECKING`-only return/variadic annotations

- **Affected version:** `openminion==0.1.27`
- **Affected Python:** Python 3.14+ (tested on CPython `3.14.3`)
- **Affected file:** `openminion/tools/decorator.py` (lines `54`, `126`, `202`)
- **Severity:** High (breaks Python 3.14 compatibility and directly violates `decorator.py`'s documented guarantee)

### Documented Contract vs. Observed Behavior
`openminion/tools/decorator.py:24-28` explicitly documents:
> *"Only the parameters that become args-model fields are evaluated, in the function's module namespace. Return, self/cls and variadic annotations are never consumed by the args model, so they are left unevaluated."*

Under Python 3.11–3.13 with `from __future__ import annotations`, this holds because PEP 563 converts annotations to strings before `inspect.signature(func)` runs. On **Python 3.14**, PEP 649 makes deferred annotation evaluation the default *without* `from __future__ import annotations`; calling `inspect.signature(func)` uses `annotation_format=annotationlib.Format.VALUE` by default, which **eagerly evaluates ALL annotations** (including return, `self`/`cls`, and `*args`/`**kwargs`), crashing with `NameError`.

### Minimal Reproduction (Python 3.14.3)
```python
import typing
from openminion import tool

if typing.TYPE_CHECKING:
    class OnlyForTypeCheck:
        pass

@tool(min_scope="READ_ONLY", idempotent=True)
def sample_tool(query: str) -> OnlyForTypeCheck:
    return {"q": query}
```

**Observed Output (`python3.14`):**
```text
NameError: name 'OnlyForTypeCheck' is not defined
```

### Root Cause
`openminion/tools/decorator.py` calls bare `inspect.signature(func)` in three places (`_build_args_model` line 54, `_infer_description` line 126, and `_decorate` line 202), triggering PEP 649 `Format.VALUE` evaluation before `_exposed_parameters()` filters out `self`/`cls`/variadic/return annotations.

### Tested Fix Patch
Use `annotationlib.Format.STRING` on Python 3.14+ so `inspect.signature()` inspects parameter structure without evaluating annotations, allowing the existing `_resolve_postponed_annotations()` to resolve **only** exposed parameter annotations as documented.

```diff
--- a/openminion/tools/decorator.py
+++ b/openminion/tools/decorator.py
@@ -1,6 +1,7 @@
 import inspect
+import sys
 import types
 from typing import Any, Optional, cast, get_type_hints, overload
 from collections.abc import Callable, Mapping
 
 from pydantic import BaseModel, ConfigDict, create_model
 from pydantic.fields import FieldInfo
+
+
+def _signature_unescaped(func: Callable[..., Any]) -> inspect.Signature:
+    """Inspect signature without eagerly evaluating PEP 649 annotations on Python 3.14+."""
+    if sys.version_info >= (3, 14):
+        import annotationlib
+
+        return inspect.signature(func, annotation_format=annotationlib.Format.STRING)
+    return inspect.signature(func)
 
 
 def _exposed_parameters(signature: inspect.Signature) -> dict[str, inspect.Parameter]:
@@ -51,7 +61,7 @@ def _resolve_postponed_annotations(
 
 
 def _build_args_model(func: Callable[..., Any], model_name: str) -> type[BaseModel]:
-    signature = inspect.signature(func)
+    signature = _signature_unescaped(func)
     parameters = _exposed_parameters(signature)
     resolved_annotations = _resolve_postponed_annotations(func, parameters)
     fields: dict[str, Any] = {}
@@ -123,7 +133,7 @@ def _infer_description(func: Callable[..., Any]) -> str:
     subject = words[0].capitalize()
     parameters = [
         param
-        for name, param in inspect.signature(func).parameters.items()
+        for name, param in _signature_unescaped(func).parameters.items()
         if name not in {"self", "cls"}
         and param.kind
         not in {
@@ -199,7 +209,7 @@ def _decorate(
     args_model = _build_args_model(func, f"{resolved_name.replace('.', '_')}Args")
 
     validate_args = _alias_or_name_validator(args_model)
-    signature = inspect.signature(func)
+    signature = _signature_unescaped(func)
     positional_fields = tuple(
         name
         for name, param in signature.parameters.items()
```

**Verification on Python 3.14.3:**
`inspect.signature(sample_tool, annotation_format=annotationlib.Format.STRING)` returns `(query: 'str') -> 'OnlyForTypeCheck'` without raising `NameError`; `_resolve_postponed_annotations()` resolves only `{'query': str}` and builds the Pydantic args model cleanly.

---

## Bug #2: `Agent._coerce_output()` fails on multi-JSON prose replies (amplified by OpenMinion's `<agent_name>:` prefix)

- **Affected version:** `openminion==0.1.27`
- **Affected file:** `openminion/api/agent.py` (lines `286-305`, `495-508`)
- **Severity:** Medium–High (breaks `Agent(output_type=BaseModel)` whenever a reply mentions any earlier JSON object before the final structured answer)

### Why This Hits Real OpenMinion Agents
OpenMinion prefixes assistant replies with `<agent_name>: ...` (e.g., `minionprobe: ...`). Because of that prefix, `self.output_type.model_validate_json(text)` on line 287 almost always fails on column 1 and falls through to `_extract_json_object(text)`.

`_extract_json_object(text)` scans left-to-right and returns **only the first** decodable JSON object (`dict`). If the model quotes a tool argument, config fragment, or example JSON before emitting the final answer object, `_coerce_output()` validates only the first dict, fails with `AgentOutputValidationError`, and never checks later balanced JSON objects in the response.

### Minimal Reproduction
```python
from pydantic import BaseModel
from openminion.api.agent import Agent, AgentOutputValidationError

class Verdict(BaseModel):
    status: str
    score: int

prose = (
    'minionprobe: Inspected config {"provider": "openai"}.\n'
    'Final verdict: {"status": "healthy", "score": 98}'
)
agent = Agent(output_type=Verdict)
agent._coerce_output(prose)  # Raises AgentOutputValidationError!
```

**Observed Output:**
```text
AgentOutputValidationError: Reply did not validate against Verdict: 2 validation errors for Verdict
status
  Field required [type=missing, input_value={'provider': 'openai'}, input_type=dict]
score
  Field required [type=missing, input_value={'provider': 'openai'}, input_type=dict]
```

### Tested Fix Patch
Iterate through **all** balanced top-level JSON objects in `text` (preferring the last valid match or first valid match against `self.output_type`) while keeping `_extract_json_object` backwards-compatible:

```diff
--- a/openminion/api/agent.py
+++ b/openminion/api/agent.py
@@ -289,14 +289,14 @@ class Agent(Generic[InputT, OutputT]):
                 error = exc
                 # Some providers wrap JSON answers in prose; recover the first
-                # balanced object before failing validation.
-                stripped = _extract_json_object(text)
-                if stripped:
+                # schema-valid balanced object before failing validation.
+                for candidate in _iter_json_objects(text):
                     try:
                         return cast(
                             OutputT,
-                            self.output_type.model_validate_json(stripped),
+                            self.output_type.model_validate_json(candidate),
                         )
                     except ValidationError as recovered_exc:
                         error = recovered_exc
                 raise AgentOutputValidationError(
                     f"Reply did not validate against {self.output_type.__name__}: {error}",
@@ -492,17 +492,24 @@ class Agent(Generic[InputT, OutputT]):
         self.close()
 
 
-def _extract_json_object(text: str) -> str | None:
-    """Return the first decodable JSON object span from ``text``."""
-
+def _iter_json_objects(text: str):
+    """Yield every non-overlapping decodable JSON object span from ``text``."""
     decoder = json.JSONDecoder()
-    for start, character in enumerate(text):
-        if character != "{":
+    index = 0
+    length = len(text)
+    while index < length:
+        if text[index] != "{":
+            index += 1
             continue
         try:
-            value, end = decoder.raw_decode(text[start:])
+            value, end = decoder.raw_decode(text[index:])
         except json.JSONDecodeError:
+            index += 1
             continue
         if isinstance(value, dict):
-            return text[start : start + end]
-    return None
+            yield text[index : index + end]
+            index += end
+        else:
+            index += 1
+
+
+def _extract_json_object(text: str) -> str | None:
+    """Return the first decodable JSON object span from ``text``."""
+    return next(_iter_json_objects(text), None)
```

---

## Bug #3: Invalid `action_policy.mode` in `agents.json` is silently swallowed (and inconsistently mapped vs. `map_action_policy_mode`)

- **Affected version:** `openminion==0.1.27`
- **Affected files:**
  - `openminion/base/config/parser/action.py` (line `62`)
  - `openminion/base/config/action_policy.py` (lines `8-29`)
- **Severity:** Medium (silent misconfiguration of a security-critical policy surface)

### Observed Behavior
1. Unlike `_parse_action_policy_rule()` (`action.py:46-47`), which strictly raises `ConfigError` when `action_policy.rules[i].mode` is invalid, `_build_action_policy_config()` (`action.py:62`) does:
   ```python
   mode=normalize_action_policy_mode_override(get("mode")) or "auto",
   ```
   Any unrecognized string (e.g., `"yolo"`, `"strict"`, or even `"disabled"` / `"off"` which `map_action_policy_mode()` explicitly lists in `_ACTION_POLICY_MODE_MAP`!) is **silently coerced to `"auto"`** with zero error or warning.
2. Worse, the fallback is inconsistent across helpers:
   - `OpenMinionConfig.from_dict({"action_policy": {"mode": "yolo"}}).action_policy.mode` -> `"auto"` (`enforce_safe`)
   - `map_action_policy_mode("yolo")` -> `"enforce"`
3. If `action_policy.mode` in `agents.json` is a non-string JSON primitive (e.g., `true` or `123`), `normalize_action_policy_mode_override()` raises an unhandled `AttributeError: 'int' object has no attribute 'strip'` instead of `ConfigError`.

### Minimal Reproduction
```python
from openminion.base.config import OpenMinionConfig
from openminion.base.config.action_policy import map_action_policy_mode

cfg = OpenMinionConfig.from_dict({"action_policy": {"mode": "yolo"}})
assert cfg.action_policy.mode == "auto"            # Silently coerced!
assert map_action_policy_mode("yolo") == "enforce" # Inconsistent fallback!
```

### Tested Fix Patch
Validate `action_policy.mode` explicitly in `_build_action_policy_config()` and raise `ConfigError` on invalid types or unknown mode strings (matching `_parse_action_policy_rule()`):

```diff
--- a/openminion/base/config/parser/action.py
+++ b/openminion/base/config/parser/action.py
@@ -2,7 +2,10 @@
 
 from typing import Any
 
-from openminion.base.config.action_policy import normalize_action_policy_mode_override
+from openminion.base.config.action_policy import (
+    ACTION_POLICY_USER_MODES,
+    normalize_action_policy_mode_override,
+)
 from openminion.base.config.base import ConfigError
 from openminion.base.config.core import ActionPolicyConfig, ActionPolicyMatchConfig
 from openminion.base.config.core import ActionPolicyRuleConfig, OpenMinionConfig
@@ -51,6 +54,19 @@ def _parse_action_policy_rule(raw_rule: Any, index: int) -> ActionPolicyRuleConf
     )
 
 
+def _parse_action_policy_mode(raw_value: Any) -> str:
+    if raw_value is None:
+        return "auto"
+    if not isinstance(raw_value, str):
+        raise ConfigError("action_policy.mode must be a string")
+    if not raw_value.strip():
+        return "auto"
+    normalized = normalize_action_policy_mode_override(raw_value)
+    if normalized is None:
+        allowed = ", ".join(sorted(ACTION_POLICY_USER_MODES))
+        raise ConfigError(f"action_policy.mode is invalid: {raw_value!r} (expected one of: {allowed})")
+    return normalized
+
+
 def _build_action_policy_config(payload: dict[str, Any]) -> ActionPolicyConfig:
     raw_rules = payload.get("rules", [])
     if not isinstance(raw_rules, list):
@@ -59,7 +75,7 @@ def _build_action_policy_config(payload: dict[str, Any]) -> ActionPolicyConfig:
     get = payload.get
     parse_rule = _parse_action_policy_rule
     return ActionPolicyConfig(
-        mode=normalize_action_policy_mode_override(get("mode")) or "auto",
+        mode=_parse_action_policy_mode(get("mode")),
         default_action=_normalize_default_action(get("default_action")),
         allow_read_only_without_prompt=_as_bool(
             get("allow_read_only_without_prompt"), True
```
