# MinionProbe

**Local-first diagnostic, regression-testing, and human-approved patching CLI agent built on the OpenMinion 0.1 Python SDK (`openminion==0.1.27`).**

- **Repository:** https://github.com/erick785/minionprobe
- **OpenMinion Fork:** https://github.com/erick785/openminion
- **Upstream OpenMinion Bug Reports & Fix PRs:**
  - Issue [#1188](https://github.com/openminion/openminion/issues/1188) → Fix PR [#1190](https://github.com/openminion/openminion/pull/1190) (`fix(tools): avoid eager PEP 649 annotation evaluation in @tool on Python 3.14+`)
  - Issue [#1189](https://github.com/openminion/openminion/issues/1189) → Fix PR [#1191](https://github.com/openminion/openminion/pull/1191) (`fix(config): validate action_policy.mode in _build_action_policy_config`)

Built for **Cortensor Hackathon #5** to help OpenMinion & Cortensor agent builders catch misconfigurations, audit SQLite runtime databases, run repeatable YAML regression suites over durable sessions, and safely apply configuration fixes or repro scripts behind OpenMinion's `ActionPolicy` approval gate.

---

## Why MinionProbe?

Building local-first agents with OpenMinion 0.1 involves multiple interacting building blocks: `agents.json` configuration, up to 17 local SQLite state databases, `@tool` risk tiers, `ActionPolicy` confirmation callbacks, durable multi-turn session resume, structured Pydantic outputs, and provider endpoints (OpenAI-compatible, Ollama, or Cortensor Portal/Nodes).

**MinionProbe** exercises and audits those exact building blocks in one repeatable CLI:

1. **Read-Only Project Diagnosis (`min_scope="READ_ONLY", idempotent=True`)**
   - Audits `.openminion/agents.json` (schema validity, invalid/bypassed `action_policy.mode`, low gateway timeouts, `demo_mode` mismatches, inline API keys, and `cortensor` provider timeout/URL checks).
   - Opens every SQLite database under `.openminion/` strictly in read-only URI mode (`mode=ro`) and runs `PRAGMA integrity_check`, `PRAGMA journal_mode`, and table row counts.
   - Scans JSONL run trace files for malformed lines and error events, and checks Python / OpenMinion SDK compatibility.
   - Synthesizes a structured verdict via OpenMinion's `Agent(output_type=AgentDiagnosisOutput)` without requiring write approvals.
2. **Repeatable YAML Regression Suite Runner (Durable Sessions + JSONL Traces)**
   - Executes YAML-defined regression scenarios (`suites/default_regression.yaml`, `suites/live_model_regression.yaml`) against an OpenMinion `APIRuntime` + `Agent`.
   - Tests read-only tool calls, typed `Agent(output_type=...)` coercion, durable SQLite session resume (`session_id` + `resume=True`), `WRITE_SAFE` approval rejection & approval, edge-case Unicode/JSON inputs, and upstream `ProviderError` handling.
   - Emits Markdown & JSON reports plus a structured JSONL execution trace from `Agent.run_stream(..., on_delta=...)`.
3. **Human-in-the-Loop Safe Patching (`min_scope="WRITE_SAFE", idempotent=False`)**
   - Proposes targeted `agents.json` fixes (`apply_config_patch`) or standalone minimal reproduction scripts (`write_repro_script`).
   - Enforces confirmation through OpenMinion's real `PolicyCtl` (`policy.db`) and `approval_callback(tool_name, args, approval_id)`:
     - **Rejected write (`False`)**: OpenMinion fails closed immediately (`Confirmation denied. The action was not run.`) — target file remains byte-for-byte unchanged (safe no-op).
     - **Approved write (`True`)**: Creates a `.bak` backup, applies the deep-merge config fix, and verifies the project transitions from `BROKEN` to `HEALTHY`.

---

## OpenMinion 0.1 SDK Architecture

```mermaid
flowchart LR
    CLI["MinionProbe CLI (Typer + Rich)"] --> RT["OpenMinion APIRuntime (.openminion/ SQLite + PolicyCtl)"]
    RT --> AG["OpenMinion Agent (tools, output_type, session_id)"]
    AG --> RO["@tool(min_scope='READ_ONLY', idempotent=True)\ninspect_project_config / inspect_sqlite_databases\ninspect_run_traces / inspect_runtime_environment"]
    AG --> WS["@tool(min_scope='WRITE_SAFE', idempotent=False)\napply_config_patch / write_repro_script"]
    WS --> GATE{"OpenMinion ActionPolicy\napproval_callback()"}
    GATE -- "Reject (False)" --> NOOP["Fail-Closed Safe No-Op\n(Zero file changes)"]
    GATE -- "Approve (True)" --> WRITE["Atomic Write + .bak Backup\n(Logged in policy.db)"]
    AG --> TRACE["Agent.run_stream(on_delta=...)\n-> JSONL Execution Trace"]
    RT --> PROV["Provider Adapter\nOpenAI-Compatible | Ollama | Cortensor | Local Mock"]
```

---

## Quickstart

### 1. Setup with `uv` (Python 3.13 recommended)

> Note: `openminion==0.1.27` installs on Python 3.14.3, but `@openminion.tool` has a PEP 649 deferred-annotation bug on 3.14 (documented with a tested patch in [`BUG_REPORTS_AND_FIXES.md`](BUG_REPORTS_AND_FIXES.md)). Use Python 3.12 or 3.13 for the cleanest experience.

```bash
uv venv --python 3.13 .venv
uv pip install --python .venv/bin/python -e ".[dev]"
.venv/bin/minionprobe version
```

### 2. Zero-Key Offline Demo & Full Test Suite

Run the complete end-to-end showcase against the included `examples/broken_agent_project` fixture using MinionProbe's deterministic local OpenAI-compatible HTTP mock server (which exercises OpenMinion's real HTTP OpenAI adapter, `PolicyCtl`, and SQLite sessions):

```bash
# Full 4-step end-to-end demo (Diagnose -> Reject Write -> Approve Write -> 7-Case Regression Suite)
.venv/bin/minionprobe demo --mock

# Run automated pytest unit, integration, regression, CLI, and SDK bug repro tests
.venv/bin/pytest -v
```

### 3. Live Model Configuration (`.env`)

Copy `.env.example` to `.env` and fill in your credentials (never commit `.env`):

```bash
cp .env.example .env
```

**OpenAI or OpenAI-compatible (OpenRouter, Groq, DeepSeek, vLLM, etc.):**
```dotenv
MINIONPROBE_PROVIDER=openai
OPENAI_API_KEY=sk-...
OPENAI_BASE_URL=https://api.openai.com/v1
MODEL_NAME=gpt-4.1-mini
```

**Local Ollama:**
```dotenv
MINIONPROBE_PROVIDER=ollama
OLLAMA_BASE_URL=http://127.0.0.1:11434
OLLAMA_MODEL=llama3.1
```

**Cortensor Portal / Router Node:**
```dotenv
MINIONPROBE_PROVIDER=cortensor
CORTENSOR_API_KEY=your-cortensor-token
CORTENSOR_BASE_URL=http://127.0.0.1:8080/api/v2/completions
CORTENSOR_MODEL=gpt-oss-20b
CORTENSOR_SESSION_ID=1
```

---

## CLI Command Reference

```bash
# 1. Instant local read-only audit (no LLM turn required)
.venv/bin/minionprobe diagnose examples/broken_agent_project --static-only

# 2. Full OpenMinion Agent read-only diagnosis with structured output & JSONL trace
.venv/bin/minionprobe diagnose examples/broken_agent_project --trace reports/diag.jsonl

# 3. Interactive human-in-the-loop safe patching (prompts y/N via OpenMinion ActionPolicy)
cp -r examples/broken_agent_project /tmp/demo_proj
.venv/bin/minionprobe patch /tmp/demo_proj              # interactive prompt
.venv/bin/minionprobe patch /tmp/demo_proj --reject     # scripted safe no-op
.venv/bin/minionprobe patch /tmp/demo_proj --approve    # scripted approved patch

# 4. Repeatable YAML regression suite (live model or --mock)
.venv/bin/minionprobe regress suites/live_model_regression.yaml --target /tmp/demo_proj
.venv/bin/minionprobe regress suites/default_regression.yaml --mock
```

---

## 5-Minute Live Demo & Video Checklist (1–5 Min Hackathon Video)

### Step A — Configure `.env` (in repo root)

Create `.env` from `.env.example` and populate your live OpenAI-compatible credentials (never commit `.env`):

```bash
cp .env.example .env
```

Set these exact keys in `.env`:
```dotenv
MINIONPROBE_PROVIDER=openai
OPENAI_API_KEY=your-real-api-key
OPENAI_BASE_URL=https://api.openai.com/v1
MODEL_NAME=gpt-4.1-mini
```
*(Any OpenAI-compatible endpoint works — e.g. OpenRouter, Groq, DeepSeek, local vLLM — or switch `MINIONPROBE_PROVIDER` to `ollama` or `cortensor` using the keys in `.env.example`.)*

### Step B — Pre-Recording Reset

```bash
rm -rf /tmp/minionprobe-live-demo && cp -r examples/broken_agent_project /tmp/minionprobe-live-demo
```

### Step C — Record These 4 Live Commands (3–4 Minutes Total)

1. **0:00–0:45 — Version & Read-Only Agent Diagnosis (`min_scope="READ_ONLY"`):**
   ```bash
   .venv/bin/minionprobe version
   .venv/bin/minionprobe diagnose /tmp/minionprobe-live-demo --trace reports/live_diag.jsonl
   ```
   *Show on screen:* OpenMinion executes `inspect_project_config` and `inspect_sqlite_databases` with zero confirmation prompts and reports all 4 issues (`ACTION_POLICY_INVALID_MODE`, `GATEWAY_TIMEOUT_TOO_LOW`, `RUNTIME_DEMO_MODE_MISMATCH`, `HARDCODED_API_KEY`).

2. **0:45–1:30 — Human-in-the-Loop Safe Patch — REJECTED (Safe No-Op):**
   ```bash
   .venv/bin/minionprobe patch /tmp/minionprobe-live-demo
   # When OpenMinion ActionPolicy prompts "Approve this write operation? [y/N]:", type: n
   ```
   *Show on screen:* OpenMinion's `PolicyCtl` intercepts `apply_config_patch` (`WRITE_SAFE`), fails closed (`Confirmation denied. The action was not run.`), and leaves `agents.json` untouched.

3. **1:30–2:15 — Human-in-the-Loop Safe Patch — APPROVED (`BROKEN` → `HEALTHY`):**
   ```bash
   .venv/bin/minionprobe patch /tmp/minionprobe-live-demo
   # When OpenMinion ActionPolicy prompts "Approve this write operation? [y/N]:", type: y
   .venv/bin/minionprobe diagnose /tmp/minionprobe-live-demo --static-only
   ```
   *Show on screen:* `.bak` backup created, patch applied, and project status transitions from `BROKEN` (4 findings) to `HEALTHY` (0 findings).

4. **2:15–3:30 — Repeatable Live Regression Suite + JSONL Execution Trace:**
   ```bash
   .venv/bin/minionprobe regress suites/live_model_regression.yaml --target /tmp/minionprobe-live-demo
   head -n 5 reports/regression_trace.jsonl
   ```
   *Show on screen:* Live read-only tool call, durable SQLite session resume (`resume=True`), rejected & approved write gate verification, Markdown report (`reports/regression_report.md`), and structured JSONL trace (`reports/regression_trace.jsonl`).

---

## Hackathon #5 Submission Artifacts

- **Published Repo:** https://github.com/erick785/minionprobe
- **Submission PR Target:** https://github.com/cortensor/community-projects
- [`BUILDING_BLOCKS_TESTED.md`](BUILDING_BLOCKS_TESTED.md) — Exact `openminion==0.1.27` building-block evaluation matrix, Python 3.14 vs 3.13 testing, SQLite DB inventory, and sanitized execution logs.
- [`WHAT_WE_LEARNED.md`](WHAT_WE_LEARNED.md) — 8 concise, actionable engineering recommendations for the OpenMinion & Cortensor teams.
- [`BUG_REPORTS_AND_FIXES.md`](BUG_REPORTS_AND_FIXES.md) — Upstream bug issues ([#1188](https://github.com/openminion/openminion/issues/1188), [#1189](https://github.com/openminion/openminion/issues/1189)) and tested fix PRs ([#1190](https://github.com/openminion/openminion/pull/1190), [#1191](https://github.com/openminion/openminion/pull/1191)) on `OpenMinion/openminion`, plus local repros in `tests/test_sdk_bug_repros.py`.
