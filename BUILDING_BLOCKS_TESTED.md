# Building blocks tested

**Environment** · macOS arm64, CPython 3.13.5, PyPI `openminion==0.1.27`. Reproduce with the [quickstart](README.md). The local HTTP server replaces model inference. The SDK runtime, tool registration, policy callbacks, SQLite state and file operations run locally.

| Component | What we verified | Boundary or failure |
|---|---|---|
| `APIRuntime.from_config_path` | Embedded runtime in a private temporary home, closed after each command | Startup registers built-ins even for short tool lists |
| `Agent` + `@tool` | Bound read tools inspected the fixture without prompting | Four expected codes must match the static report |
| `output_type` | Pydantic validation succeeded in the mock diagnosis | Earlier JSON can defeat extraction ([#1168](https://github.com/openminion/openminion/issues/1168)). Static fallback is labeled |
| `ActionPolicy` | A denied write left the target unchanged. An approved write produced a matching backup and a healthy static re-check | Unknown config modes can silently select auto ([#1189](https://github.com/openminion/openminion/issues/1189)) |
| SQLite + `resume=True` | A second turn recalled the token with matching session and thread IDs | Same runtime only. State is removed on exit |
| `run_stream` | JSONL records selected phase fields and approval outcomes | An invalid internal closure judgment can stop a turn after tool execution |
| OpenAI adapter | Local HTTP tool calls, Unicode input and `ProviderError` containing HTTP 500 | The mock accepts JSON and SSE. It cannot establish live model reliability |
| Python 3.14.3 | Isolated decorator repro raised the expected `NameError` ([#1188](https://github.com/openminion/openminion/issues/1188)) | Only this repro was verified on 3.14 |

## Evidence

- `pytest -v` on 3.13.5 yielded 26 passed, 1 skipped. `minionprobe demo --mock` passed seven scenarios. The fixture contains a fake inline key and one synthetic database.
- `tests/test_safety.py` covers path drift, replay, closed WAL snapshots, fallback labeling, unknown YAML fields, environment precedence and non-interactive refusal.
- **Live model** · Pending. The four live cases cover read tools, resume and both approval outcomes. Ollama and Cortensor are configuration paths only. The inspector compares Cortensor's resolved precommit budget with the SDK's completion headroom.
- **Upstream** · [Reproduction commands and fix validation](BUG_REPORTS_AND_FIXES.md). [Product feedback](WHAT_WE_LEARNED.md).

<details>
<summary>Earlier embedded SDK observations</summary>

A separate echo smoke run on a fresh home produced 17 SQLite files after the first turn, including both `memory/memory.db` and `state/brain/memory.db`. Logs showed both sets of migrations. During a multi-tool experiment the SDK emitted `brain.closure_gate.started` and then reported `closure judgment unavailable`. We check filesystem postconditions independently because a failed turn can already have written data.

</details>
