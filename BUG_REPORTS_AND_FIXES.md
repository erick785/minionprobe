# OpenMinion 0.1.27 — Bug Reports & Upstream Fix PRs

All three bugs below were discovered and reproduced empirically against **`openminion==0.1.27`** (PyPI) and upstream `OpenMinion/openminion` (`dev` `9240d6d7` / `main` `77f0754b`) while building **MinionProbe**. Executable reproductions live in [`tests/test_sdk_bug_repros.py`](tests/test_sdk_bug_repros.py).

## Upstream Status Summary

| # | Bug | Upstream Status | Issue | Fix PR (`dev`) |
|---|---|---|---|---|
| 1 | `@openminion.tool` Python 3.14 PEP 649 `NameError` crash on `TYPE_CHECKING`-only return/variadic annotations | **Submitted (Original)** | [#1188](https://github.com/openminion/openminion/issues/1188) | [#1190](https://github.com/openminion/openminion/pull/1190) |
| 2 | `_build_action_policy_config` silently coerces invalid `action_policy.mode` & raises `AttributeError` on non-string modes | **Submitted (Original)** | [#1189](https://github.com/openminion/openminion/issues/1189) | [#1191](https://github.com/openminion/openminion/pull/1191) |
| 3 | `Agent._coerce_output()` / `_extract_json_object()` fails when prose contains an earlier JSON object | **Skipped (Duplicate of #1168)** | Existing: [#1168](https://github.com/openminion/openminion/issues/1168) | — |

---

## Bug #1: `@openminion.tool` crashes with `NameError` on Python 3.14 (PEP 649) for `TYPE_CHECKING`-only return/variadic annotations

- **Upstream Issue:** https://github.com/openminion/openminion/issues/1188
- **Upstream Fix PR:** https://github.com/openminion/openminion/pull/1190 (`base: dev`)
- **Affected version:** `openminion==0.1.27`, `dev` (`9240d6d7`), `main` (`77f0754b`)
- **Affected Python:** Python 3.14+ (verified on CPython `3.14.3`)
- **Affected file:** `src/openminion/tools/decorator.py` (lines `54`, `126`, `202`)

### Root Cause
`src/openminion/tools/decorator.py` explicitly promises that return, `self`/`cls`, and variadic annotations are never evaluated. On Python 3.14 (PEP 649 deferred evaluation), calling bare `inspect.signature(func)` uses `annotation_format=annotationlib.Format.VALUE`, which eagerly evaluates all annotations on `func` before `_exposed_parameters()` filters them out — crashing with `NameError`.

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

**Observed Output (`python3.14`):** `NameError: name 'OnlyForTypeCheck' is not defined`

### Submitted Fix & Validation (PR #1190)
- Added `_signature()` in `src/openminion/tools/decorator.py` calling `inspect.signature(func, annotation_format=annotationlib.Format.FORWARDREF)` on Python 3.14+ (preserving closure-local exposed annotations while keeping unexposed return/variadic annotations unevaluated) and extended `_resolve_postponed_annotations()` to handle `typing.ForwardRef` alongside `str`.
- Added 2 regression tests in `tests/tools/test_decorator.py` using `compile(..., dont_inherit=True)`.
- **Validation:**
  - Python `3.13.5`: `PYTHONPATH=src pytest -q tests/tools/test_decorator.py` -> **35 passed in 2.09s**
  - Python `3.14.3`: `PYTHONPATH=src pytest -q tests/tools/test_decorator.py` -> **35 passed in 1.65s**

---

## Bug #2: `_build_action_policy_config` silently coerces invalid `action_policy.mode` values and raises `AttributeError` on non-string modes

- **Upstream Issue:** https://github.com/openminion/openminion/issues/1189
- **Upstream Fix PR:** https://github.com/openminion/openminion/pull/1191 (`base: dev`)
- **Affected version:** `openminion==0.1.27`, `dev` (`9240d6d7`), `main` (`77f0754b`)
- **Affected file:** `src/openminion/base/config/parser/action.py` (line `62`)

### Root Cause
Unlike `_parse_action_policy_rule()` (lines 46–47, which raises `ConfigError` on invalid rule modes), `_build_action_policy_config()` calls `normalize_action_policy_mode_override(get("mode")) or "auto"` directly. Unrecognized strings (`"yolo"`, `"strict"`, `"disabled"`, `"off"`) are silently coerced to `"auto"` (inconsistently with `map_action_policy_mode()`, which falls back to `"enforce"`), and non-string JSON values (`123`, `true`) raise an unhandled `AttributeError`.

### Minimal Reproduction
```python
from openminion.base.config import OpenMinionConfig
from openminion.base.config.action_policy import map_action_policy_mode

cfg = OpenMinionConfig.from_dict({"action_policy": {"mode": "yolo"}})
assert cfg.action_policy.mode == "auto"            # Silently coerced!
assert map_action_policy_mode("yolo") == "enforce" # Inconsistent fallback!
OpenMinionConfig.from_dict({"action_policy": {"mode": 123}})  # AttributeError!
```

### Submitted Fix & Validation (PR #1191)
- Validated `raw_mode` inline in `_build_action_policy_config()` (preserving `None` / omitted / blank -> `"auto"` and valid case/whitespace-insensitive user modes `ask`/`auto`/`bypass`, while raising `ConfigError` on non-string or unknown values) while keeping `src/openminion/base/config/parser/action.py` within all `scripts/validate/base_charter.py` monotonic budgets (`97` LOC, `5` callables, `24` max callable LOC).
- Added parametrized regression tests in `tests/policy/test_policy_service.py`.
- **Validation:**
  - `python scripts/validate/base_charter.py` -> **`ok: true`**, `base LOC: 9596/9596`
  - `PYTHONPATH=src pytest -q tests/policy/test_policy_service.py tests/base/test_base_charter_validator.py tests/config/test_storage_config.py tests/config/test_unified_channel_config.py tests/integration/test_unified_config_roundtrip.py` -> **131 passed, 2 skipped in 23.13s**

---

## Bug #3 (Independently Reproduced — Skipped Upstream Filing as Duplicate of #1168)

- **Existing Upstream Issue:** https://github.com/openminion/openminion/issues/1168 (`Agent(output_type=BaseModel) fails when prose contains an earlier JSON object or a respond tool envelope`)
- **Affected file:** `src/openminion/api/agent.py` (lines `286-305`, `495-508`)
- **Observation:** OpenMinion prefixes replies with `<agent_name>: `, forcing `Agent(output_type=BaseModel)` through `_extract_json_object()`, which stops at the first `{...}` dict in prose and raises `AgentOutputValidationError` even when a valid target JSON object appears afterward. Kept as a local regression observation in [`tests/test_sdk_bug_repros.py`](tests/test_sdk_bug_repros.py); no duplicate upstream issue or PR was filed.
