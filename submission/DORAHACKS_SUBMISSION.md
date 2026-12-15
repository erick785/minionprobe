# Cortensor Hackathon #5 — DoraHacks BUIDL Submission Draft

> Copy and paste each field below into the DoraHacks Hackathon #5 submission form. Replace `{{DEMO_VIDEO_URL}}` (and `{{LIVE_MODEL_USED}}`) once your 1–5 minute live-model recording is uploaded.

---

## Project Name
`MinionProbe`

## Tagline (One-Liner)
Local-first diagnostic, regression-testing, and human-approved patching CLI agent built on the OpenMinion 0.1 Python SDK.

## Tracks / Tags
`OpenMinion`, `Cortensor`, `Developer Tools`, `AI Agents`, `Python SDK`, `Testing & Observability`, `ActionPolicy`

## Public GitHub Repository
`https://github.com/erick785/minionprobe`

## Demo Video URL (1–5 Minutes)
`{{DEMO_VIDEO_URL}}`

## Short Description / Overview
**MinionProbe** is a focused, local-first Python CLI agent built on the **OpenMinion `0.1.27` Python SDK** that helps OpenMinion and Cortensor builders diagnose misconfigured agent projects, audit local SQLite runtime databases, execute repeatable YAML regression suites over durable sessions, and safely apply configuration fixes or repro scripts behind human-in-the-loop approval gates.

### What It Does
1. **Read-Only Project Audit (`@tool(min_scope="READ_ONLY", idempotent=True)`):**
   - Validates `.openminion/agents.json` (schema checks, invalid or bypassed `action_policy.mode`, low gateway timeouts, `demo_mode` mismatches, hardcoded inline API keys, and Cortensor-specific URL & `precommit_timeout_seconds` checks).
   - Audits every SQLite database under `.openminion/` strictly in read-only URI mode (`mode=ro`) using `PRAGMA integrity_check`, `PRAGMA journal_mode`, and table row counts.
   - Scans JSONL execution traces for malformed lines and error events, checks Python/OpenMinion compatibility, and synthesizes a typed verdict via OpenMinion `Agent(output_type=AgentDiagnosisOutput)`.
2. **Repeatable YAML Regression Runner (Durable Sessions + JSONL Traces):**
   - Runs declarative YAML suites (`suites/live_model_regression.yaml`, `suites/default_regression.yaml`) against an OpenMinion `APIRuntime` + `Agent`.
   - Verifies read-only tool calling, structured Pydantic output coercion, durable SQLite multi-turn session resume (`session_id` + `resume=True`), `WRITE_SAFE` approval rejection & approval, Unicode/JSON edge-case inputs, and `ProviderError` handling.
   - Emits Markdown & JSON reports plus a structured JSONL trace captured from `Agent.run_stream(..., on_delta=...)`.
3. **Human-in-the-Loop Safe Patching (`@tool(min_scope="WRITE_SAFE", idempotent=False)`):**
   - Proposes targeted `agents.json` repairs (`apply_config_patch`) or standalone minimal repro scripts (`write_repro_script`).
   - Enforces confirmation through OpenMinion's real `PolicyCtl` (`policy.db`) and `approval_callback(tool_name, args, approval_id)`, demonstrating both **Rejected write (fail-closed safe no-op)** and **Approved write (`.bak` backup + `BROKEN` → `HEALTHY`)**.

### OpenMinion 0.1 SDK Building Blocks Tested & Actionable Feedback
- Full building-block matrix & sanitized logs: [`BUILDING_BLOCKS_TESTED.md`](https://github.com/erick785/minionprobe/blob/main/BUILDING_BLOCKS_TESTED.md)
- 8 actionable engineering recommendations for the OpenMinion & Cortensor teams: [`WHAT_WE_LEARNED.md`](https://github.com/erick785/minionprobe/blob/main/WHAT_WE_LEARNED.md)
- Detailed bug reports & executable repros: [`BUG_REPORTS_AND_FIXES.md`](https://github.com/erick785/minionprobe/blob/main/BUG_REPORTS_AND_FIXES.md)

### Upstream OpenMinion Contributions (Original Bugs + Tested Fix PRs)
- **Bug #1 (Python 3.14 PEP 649 `@tool` `NameError` crash):**
  - Issue: https://github.com/openminion/openminion/issues/1188
  - Fix PR: https://github.com/openminion/openminion/pull/1190 (`35 passed` on Python 3.13.5 & `35 passed` on Python 3.14.3)
- **Bug #2 (Silent coercion & `AttributeError` on invalid `action_policy.mode`):**
  - Issue: https://github.com/openminion/openminion/issues/1189
  - Fix PR: https://github.com/openminion/openminion/pull/1191 (`base_charter.py ok: true` + `131 passed, 2 skipped`)

### How to Run & Reproduce
```bash
git clone https://github.com/erick785/minionprobe.git && cd minionprobe
uv venv --python 3.13 .venv
uv pip install --python .venv/bin/python -e ".[dev]"

# Zero-key end-to-end demo & automated test suite
.venv/bin/minionprobe demo --mock
.venv/bin/pytest -v

# Live-model run (after setting OPENAI_API_KEY / OPENAI_BASE_URL / MODEL_NAME in .env)
cp -r examples/broken_agent_project /tmp/minionprobe-live-demo
.venv/bin/minionprobe diagnose /tmp/minionprobe-live-demo --trace reports/live_diag.jsonl
.venv/bin/minionprobe patch /tmp/minionprobe-live-demo
.venv/bin/minionprobe regress suites/live_model_regression.yaml --target /tmp/minionprobe-live-demo
```

### Live Model Used in Demo Video
- Provider / Model: `{{LIVE_MODEL_USED}}` (OpenAI-compatible endpoint via `.env`)
- OpenMinion SDK: `openminion==0.1.27` on Python `3.13.5`
- Community Projects PR: `https://github.com/cortensor/community-projects` (branch `dev-erick785`, `tools/minionprobe/`)
