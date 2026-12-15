# Release Notes – MinionProbe

## v0.1.0 – 2026-12-15
- Initial Cortensor Hackathon #5 release built on `openminion==0.1.27`.
- Added read-only OpenMinion project diagnostics (`inspect_project_config`, `inspect_sqlite_databases`, `inspect_run_traces`, `inspect_runtime_environment`) via `@openminion.tool(min_scope="READ_ONLY", idempotent=True)`.
- Added human-in-the-loop safe patching (`apply_config_patch`, `write_repro_script`) via `@openminion.tool(min_scope="WRITE_SAFE", idempotent=False)` and OpenMinion `ActionPolicy` `approval_callback`.
- Added repeatable YAML regression suite runner over durable OpenMinion SQLite sessions (`resume=True`) with Markdown/JSON reports and `Agent.run_stream` JSONL traces.
- Added deterministic local OpenAI-compatible HTTP mock server (`--mock`) plus `.env` support for OpenAI-compatible, Ollama, and Cortensor endpoints.
- Added `BUILDING_BLOCKS_TESTED.md`, `WHAT_WE_LEARNED.md`, `BUG_REPORTS_AND_FIXES.md`, and 16 pytest tests (15 passed, 1 skipped on Python 3.13.5; Python 3.14.3 repro verified).
- Submitted 2 original upstream `OpenMinion/openminion` bug issues (#1188, #1189) and tested Fix PRs (#1190, #1191).
