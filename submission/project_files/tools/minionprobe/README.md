# MinionProbe

**Local-first diagnostic, regression-testing, and human-approved patching CLI agent built on the OpenMinion 0.1 Python SDK (`openminion==0.1.27`).**

- **Canonical Source Repository:** https://github.com/erick785/minionprobe
- **Demo Video (1–5 min):** {{DEMO_VIDEO_URL}}
- **DoraHacks BUIDL:** {{DORAHACKS_BUIDL_URL}}
- **License:** MIT (`LICENSE`)
- **Upstream OpenMinion Bug Reports & Fix PRs:**
  - Issue [#1188](https://github.com/openminion/openminion/issues/1188) → Fix PR [#1190](https://github.com/openminion/openminion/pull/1190) (`fix(tools): avoid eager PEP 649 annotation evaluation in @tool on Python 3.14+`)
  - Issue [#1189](https://github.com/openminion/openminion/issues/1189) → Fix PR [#1191](https://github.com/openminion/openminion/pull/1191) (`fix(config): validate action_policy.mode in _build_action_policy_config`)

---

## What MinionProbe Does

1. **Read-Only Project Diagnosis (`@tool(min_scope="READ_ONLY", idempotent=True)`):**
   Audits `.openminion/agents.json` (schema, `action_policy.mode`, gateway timeouts, `demo_mode` mismatches, inline API keys, Cortensor timeout/URL hygiene), checks all local SQLite DBs in strict read-only URI mode (`PRAGMA integrity_check` + row counts), scans JSONL traces, and synthesizes a typed verdict via `Agent(output_type=AgentDiagnosisOutput)`.
2. **Repeatable YAML Regression Suite Runner (`suites/`):**
   Executes declarative scenarios through OpenMinion's durable SQLite sessions (`session_id` + `resume=True`), testing tool calls, typed outputs, approval rejection/approval, edge inputs, and `ProviderError` handling while emitting Markdown/JSON reports and `Agent.run_stream` JSONL traces.
3. **Human-in-the-Loop Safe Patching (`@tool(min_scope="WRITE_SAFE", idempotent=False)`):**
   Proposes targeted `agents.json` fixes (`apply_config_patch`) or minimal repro scripts (`write_repro_script`) gated by OpenMinion's `PolicyCtl` and `approval_callback` — cleanly verifying both **Rejected write (safe no-op)** and **Approved write (`.bak` backup + heal `BROKEN` → `HEALTHY`)**.

## Quickstart

```bash
uv venv --python 3.13 .venv
uv pip install --python .venv/bin/python -e ".[dev]"

# Zero-key end-to-end showcase & tests
.venv/bin/minionprobe demo --mock
.venv/bin/pytest -v

# Live-model run (set OPENAI_API_KEY, OPENAI_BASE_URL, MODEL_NAME in .env)
cp .env.example .env
cp -r examples/broken_agent_project /tmp/minionprobe-live-demo
.venv/bin/minionprobe diagnose /tmp/minionprobe-live-demo --trace reports/live_diag.jsonl
.venv/bin/minionprobe patch /tmp/minionprobe-live-demo
.venv/bin/minionprobe regress suites/live_model_regression.yaml --target /tmp/minionprobe-live-demo
```

## Hackathon #5 Documentation

- [`BUILDING_BLOCKS_TESTED.md`](./BUILDING_BLOCKS_TESTED.md)
- [`WHAT_WE_LEARNED.md`](./WHAT_WE_LEARNED.md)
- [`BUG_REPORTS_AND_FIXES.md`](./BUG_REPORTS_AND_FIXES.md)
- [`STATUS.md`](./STATUS.md)
- [`RELEASE.md`](./RELEASE.md)
- [`PROJECTS.yml`](./PROJECTS.yml)
