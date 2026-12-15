# What We Learned — Actionable Feedback for the OpenMinion & Cortensor Teams

Building **MinionProbe** on **`openminion==0.1.27`** confirmed that OpenMinion's core primitives (`@tool` risk tiers, fail-closed `ActionPolicy` confirmation gating, typed `Agent(output_type=...)`, SQLite durable sessions with `resume=True`, structured `openminion.phase-status.v1` stream events, and native `CortensorProviderConfig`) are genuinely well-thought-out for local-first agent builders.

Below are the highest-leverage improvements we recommend to make OpenMinion 0.1 even faster, safer, and easier to adopt across Cortensor builder workflows.

---

## 1. Add a Lightweight / Opt-In Tool Bootstrap Profile for Embedded SDK Usage
- **Observation:** Calling `APIRuntime.from_config_path()` eagerly imports and registers **35+ built-in tool families** (Playwright, K8s, IaC, GitOps, Weather, Cloud Ops, Security Scanning, Search providers, etc.) and initializes **17 SQLite databases** — even when a developer builds a focused Python `Agent(tools=[my_tool_1, my_tool_2])` that only uses custom `@tool`s.
- **Impact:** Adds multi-second cold-start latency, increases memory/disk footprint, and makes unit/integration test suites heavier than necessary.
- **Recommendation:** Support a first-class config/constructor option such as `APIRuntime.from_config_path(..., tool_bootstrap="minimal")` (or `runtime.builtin_tools: []`) plus lazy SQLite initialization so unused subsystems (`ops`, `skills`, `retrieve`, `memory` when `memory_enabled=false`) do not create databases on disk.

## 2. Consolidate Dual `memory.db` Initialization
- **Observation:** A single fresh `--home-root` currently creates both `.openminion/memory/memory.db` and `.openminion/state/brain/memory.db`, causing migrations `v1`–`v10` to run twice during startup + first turn.
- **Recommendation:** Unify around a single canonical memory DB path per data root (or skip `BrainBridgeService` memory DB initialization when `runtime.memory_enabled` is `false`).

## 3. Make the BrainRunner Closure Gate Resilient for Small / Decentralized Models (Cortensor & Ollama)
- **Observation:** After multi-tool turns, `BrainRunner` invokes a secondary LLM **Closure Gate Judge** (`ClosureJudgment` JSON). If the model returns natural language or slightly malformed JSON instead of strict `ClosureJudgment`, OpenMinion aborts the entire turn as `unverified` — even after every tool succeeded.
- **Impact:** On smaller local Ollama models or decentralized Cortensor nodes (where extra structured judge calls add both latency and schema-adherence risk), this can turn successful tool executions into hard user-facing failures.
- **Recommendation:** Expose an explicit `Agent` / `RuntimeConfig` option (e.g., `closure_gate_mode: "strict" | "best_effort" | "off"`) so builders targeting Cortensor or lightweight local models can skip the extra judge round-trip or degrade gracefully to the model's final answer when tools already succeeded.

## 4. Don't Prefix `Agent(output_type=BaseModel)` Replies with `<agent_name>:` — and Fix Multi-JSON Extraction
- **Observation:** OpenMinion prefixes final replies with `<agent_name>: `, forcing `Agent(output_type=BaseModel)` off the direct JSON fast path into `_extract_json_object()`, which only inspects the *first* `{...}` dict in the string (see [`BUG_REPORTS_AND_FIXES.md`](BUG_REPORTS_AND_FIXES.md) Bug #2).
- **Recommendation:**
  1. Skip prepending `<agent_name>: ` when `output_type` is a Pydantic `BaseModel` (or strip the known prefix before `model_validate_json`).
  2. Iterate all balanced JSON objects in `_coerce_output()` instead of stopping at the first non-matching `{...}`.

## 5. Fail Fast on Invalid `action_policy.mode` Configuration
- **Observation:** `OpenMinionConfig.from_dict()` strictly raises `ConfigError` on invalid `action_policy.rules[i].mode`, yet silently swallows typos in top-level `action_policy.mode` (coercing `"yolo"`, `"strict"`, or even `"disabled"`/`"off"` to `"auto"`).
- **Recommendation:** Validate `action_policy.mode` strictly in `_build_action_policy_config()` and raise `ConfigError` on unknown values (ready-to-apply patch in [`BUG_REPORTS_AND_FIXES.md`](BUG_REPORTS_AND_FIXES.md) Bug #3).

## 6. Support Python 3.14 PEP 649 Deferred Annotations in `@openminion.tool`
- **Observation:** Python 3.14 is already shipping via Homebrew (`3.14.3`). While `openminion==0.1.27` installs cleanly on 3.14, `@tool` calls bare `inspect.signature(func)` which eagerly evaluates `TYPE_CHECKING`-only return/variadic annotations under PEP 649, crashing with `NameError`.
- **Recommendation:** Use `inspect.signature(func, annotation_format=annotationlib.Format.STRING)` on Python 3.14+ (ready-to-apply patch in [`BUG_REPORTS_AND_FIXES.md`](BUG_REPORTS_AND_FIXES.md) Bug #1).

## 7. Improve Headless / Embedded CLI Ergonomics
- **Observation:** `openminion config init --provider echo` defaults to `process_mode: "daemon"` and `daemon_auto_start: true`. In CI, containers, or sandboxed agent workspaces, embedded one-shot execution (`process_mode: "embedded"`, `daemon_auto_start: false`) is far more predictable.
- **Recommendation:** Add an `--embedded` flag to `openminion config init` (or default `openminion run` / `openminion doctor` to embedded mode when no daemon is running and `OPENMINION_EMBEDDED=1` is set).

## 8. Keep Downstream CLI Startup Fast with Lazy Imports
- **What Worked Great:** `openminion/__init__.py` already uses lazy `__getattr__`, making `import openminion` nearly instant.
- **Tip for SDK Docs:** Document in the Quickstart that `from openminion import Agent, APIRuntime` triggers full runtime imports, so CLI tools built on OpenMinion should import `Agent`/`APIRuntime` lazily inside commands that run turns (cutting `minionprobe version` and `--static-only` startup from >10s under load to <1s).
