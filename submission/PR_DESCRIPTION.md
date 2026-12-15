# Cortensor Hackathon #5 — GitHub PR Description (`cortensor/community-projects`)

> **Target Repo:** `https://github.com/cortensor/community-projects` (base: `main`)  
> **Fork Ready:** `https://github.com/erick785/community-projects` (push to developer branch `dev-erick785` per repo workflow)  
> **PR Title:** `[Hackathon #5] feat(tools): add minionprobe (v0.1.0, MIT, openminion==0.1.27)`  
> **Before submitting:** Replace `{{DEMO_VIDEO_URL}}` (and optional `{{DORAHACKS_BUIDL_URL}}` / `{{LIVE_MODEL_USED}}`) after recording the 1–5 minute live-model demo video.

---

### Summary
Adds **MinionProbe** (`tools/minionprobe`), a local-first diagnostic, regression-testing, and human-approved patching CLI agent built on the **OpenMinion `0.1.27` Python SDK** for **Cortensor Hackathon #5**.

MinionProbe helps OpenMinion and Cortensor builders catch misconfigurations (`agents.json`, invalid/bypassed `action_policy.mode`, low gateway timeouts, inline API keys, Cortensor timeout/URL issues), audit every local `.openminion/` SQLite database strictly in read-only mode (`PRAGMA integrity_check` + table row counts), execute repeatable YAML regression suites over durable SQLite sessions with JSONL execution traces, and apply config fixes or minimal repro scripts behind OpenMinion's fail-closed `ActionPolicy` confirmation gate.

### Hackathon #5 Checklist
- [x] **Uses the OpenMinion 0.1 SDK as a meaningful part of the runtime** (`openminion==0.1.27`: `APIRuntime`, `Agent`, `@tool`, `ActionPolicy` / `PolicyCtl`, durable SQLite sessions + `resume=True`, `output_type`, `run_stream`)
- [x] **One repeatable workflow** (`minionprobe diagnose` → `minionprobe patch` reject/approve → `minionprobe regress`)
- [x] **Public source repository & README:** https://github.com/erick785/minionprobe (`tools/minionprobe/README.md`)
- [x] **Short explanation of the OpenMinion SDK workflow:** `tools/minionprobe/README.md`
- [x] **One working example:** `minionprobe diagnose examples/broken_agent_project`, `minionprobe patch`, `minionprobe regress suites/live_model_regression.yaml`, and zero-key `minionprobe demo --mock`
- [x] **Building Blocks Tested:** `tools/minionprobe/BUILDING_BLOCKS_TESTED.md`
- [x] **What We Learned (Actionable SDK Feedback):** `tools/minionprobe/WHAT_WE_LEARNED.md`
- [x] **MIT License, `STATUS.md`, `RELEASE.md`, `PROJECTS.yml`:** included under `tools/minionprobe/`
- [ ] **Real model-backed run shown in 1–5 minute demo video:** {{DEMO_VIDEO_URL}}
- [ ] **DoraHacks BUIDL:** {{DORAHACKS_BUIDL_URL}}

### OpenMinion 0.1 SDK Workflow & Building Blocks Exercised
- **Managed Runtime (`openminion.APIRuntime`):** `APIRuntime.from_config_path()` with isolated `--home-root`, `runtime_posture()` introspection, and deterministic `runtime.close()` cleanup.
- **Typed Agent & Streaming Traces (`openminion.Agent`):** `Agent(runtime=..., tools=..., output_type=AgentDiagnosisOutput, session_id=...)` with `run_stream(..., on_delta=...)` capturing `openminion.phase-status.v1` events into JSONL traces.
- **Policy-Gated `@openminion.tool` Risk Tiers:**
  - `min_scope="READ_ONLY", idempotent=True` (`inspect_project_config`, `inspect_sqlite_databases`, `inspect_run_traces`, `inspect_runtime_environment`) — executes without confirmation prompts.
  - `min_scope="WRITE_SAFE", idempotent=False` (`apply_config_patch`, `write_repro_script`) — intercepted by OpenMinion's `PolicyCtl` (`policy.db`) and routed through `approval_callback(tool_name, args, approval_id)`. Verified both **Rejected write** (fail-closed safe no-op, zero file mutations) and **Approved write** (`.bak` backup + deep-merge config heal `BROKEN` → `HEALTHY`).
- **Durable SQLite Sessions (`resume=True`):** Multi-turn token persistence & recall verified across `session_id` + `resume=True`.
- **Provider Support:** OpenAI-compatible (`OPENAI_API_KEY`, `OPENAI_BASE_URL`, `MODEL_NAME`), local Ollama, Cortensor Router/Portal (`CortensorProviderConfig` schema + timeout/URL checks), plus a local HTTP OpenAI-compatible mock server for deterministic CI (`pytest -v` → **15 passed, 1 skipped**; `minionprobe demo --mock` → **7/7 passing scenarios**).

### Upstream OpenMinion Bug Reports & Tested Fix PRs (Bonus Track)
While building and stress-testing MinionProbe on `openminion==0.1.27` (and `dev` `9240d6d7`), we found and submitted **2 original bugs + tested Fix PRs** (and skipped a 3rd bug already tracked in `#1168`):
- **Issue #1188:** https://github.com/openminion/openminion/issues/1188 — `bug(tools): @tool crashes with NameError on Python 3.14 (PEP 649) for TYPE_CHECKING-only return or variadic annotations`
  - **Fix PR #1190:** https://github.com/openminion/openminion/pull/1190 (`35 passed` on Python 3.13.5 and `35 passed` on Python 3.14.3)
- **Issue #1189:** https://github.com/openminion/openminion/issues/1189 — `bug(config): _build_action_policy_config silently coerces invalid action_policy.mode values and raises AttributeError on non-string modes`
  - **Fix PR #1191:** https://github.com/openminion/openminion/pull/1191 (`scripts/validate/base_charter.py` `ok: true` + `131 passed, 2 skipped`)
- Full write-up & executable repros: `tools/minionprobe/BUG_REPORTS_AND_FIXES.md` & `tools/minionprobe/tests/test_sdk_bug_repros.py`

### Environment & Live Run Note
- **OpenMinion SDK:** `openminion==0.1.27` (Python `3.13.5` primary runtime; compatibility audited on Python `3.14.3`)
- **Live Model Recorded in Video:** `{{LIVE_MODEL_USED}}` (OpenAI-compatible endpoint via `.env`)
- **Automated Tests:** `.venv/bin/pytest -v` → `15 passed, 1 skipped` (Py3.14-only PEP 649 repro verified on Python 3.14.3)

Submitted for Cortensor Hackathon #5.
