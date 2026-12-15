# Project Status – MinionProbe

**Maintainer:** @erick785  
**Current Version:** v0.1.0  
**Status:** Active  
**Source Repository:** https://github.com/erick785/minionprobe

---

## Current State

- Built on **OpenMinion `0.1.27`** (`APIRuntime`, `Agent`, `@tool`, `ActionPolicy` / `PolicyCtl`, durable SQLite sessions with `resume=True`, typed `output_type`, and `run_stream` JSONL traces).
- Read-only diagnostic engine auditing `agents.json`, all `.openminion/` SQLite databases (`mode=ro` + `PRAGMA integrity_check`), JSONL run traces, Cortensor provider timeout/URL hygiene, and Python/SDK compatibility.
- Repeatable YAML regression runner (`suites/default_regression.yaml`, `suites/live_model_regression.yaml`) emitting Markdown reports, JSON reports, and structured JSONL execution traces.
- Guarded `WRITE_SAFE` patching (`apply_config_patch`, `write_repro_script`) behind OpenMinion's `approval_callback` with verified Approved write (`.bak` backup + heal) and Rejected write (safe no-op).
- Automated test suite (`pytest -v`): **15 passed, 1 skipped** (Python 3.14-only PEP 649 repro verified separately on Python 3.14.3).
- Upstream OpenMinion contributions submitted under `@erick785`:
  - Issue [#1188](https://github.com/openminion/openminion/issues/1188) → Fix PR [#1190](https://github.com/openminion/openminion/pull/1190)
  - Issue [#1189](https://github.com/openminion/openminion/issues/1189) → Fix PR [#1191](https://github.com/openminion/openminion/pull/1191)

## Next Steps

- Track review/merge of upstream PRs [#1190](https://github.com/openminion/openminion/pull/1190) and [#1191](https://github.com/openminion/openminion/pull/1191) on `OpenMinion/openminion`.
- Add optional live Cortensor Router session-pool probing once Portal credentials are available.
- Add CI workflow badge and PyPI packaging for `minionprobe`.

## Known Issues

- On Python `3.14.x`, `openminion==0.1.27`'s `@tool` decorator raises `NameError` for `TYPE_CHECKING`-only return/variadic annotations without `from __future__ import annotations` (fix submitted in PR [#1190](https://github.com/openminion/openminion/pull/1190); Python `3.13.5` is recommended until released).
- OpenMinion's `BrainRunner` invokes an internal LLM closure judge after multi-tool turns; very small local models that do not emit strict `ClosureJudgment` JSON may trigger `closure judgment unavailable`.
