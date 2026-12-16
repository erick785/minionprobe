# MinionProbe

Find broken OpenMinion settings, review a proposed repair, then prove what changed. The CLI checks the file hash after a refusal and verifies both the backup and the repaired configuration after approval.

**[Watch the 61-second live demo](https://x.com/yerick785/status/2133105259786760336)** · [Recording guide](submission/RECORDING.md) · [SDK evidence](BUILDING_BLOCKS_TESTED.md) · [Upstream fixes](BUG_REPORTS_AND_FIXES.md)

```bash
git clone https://github.com/erick785/minionprobe.git
cd minionprobe
uv venv --python 3.13 .venv
uv pip install --python .venv/bin/python -e ".[dev]"
.venv/bin/minionprobe demo --mock
.venv/bin/pytest -v
```

**Verified locally** on Python 3.13.5 and `openminion==0.1.27`. The local HTTP mock passed **7/7** scenarios. Pytest passed **32 tests** and skipped the Python 3.14-only repro. The [DeepSeek Flash (`deepseek-flash`) run](BUILDING_BLOCKS_TESTED.md#deepseek-verification) passed **4/4 live cases**. Upstream OpenMinion contributions: [Issue #1188](https://github.com/openminion/openminion/issues/1188) / [PR #1190](https://github.com/openminion/openminion/pull/1190) and [Issue #1189](https://github.com/openminion/openminion/issues/1189) / [PR #1191](https://github.com/openminion/openminion/pull/1191).

| Demo step | Result on the disposable fixture |
|---|---|
| Diagnose | Four findings, one synthetic SQLite database checked |
| Reject | SHA-256 prefix unchanged at `62c37121ff9b` |
| Approve | Backup verified, new prefix `4b37f622db41`, static checks healthy |
| Regress | Tool use, typed output, session resume, deny/allow, Unicode and HTTP 500 |

## Run with a real LLM

Copy `.env.example` to `.env` and fill in the five verified [DeepSeek](https://api-docs.deepseek.com/) settings:

```dotenv
MINIONPROBE_PROVIDER=openai
OPENAI_API_KEY=<your-deepseek-key>
OPENAI_BASE_URL=https://api.deepseek.com/v1
MODEL_NAME=deepseek-flash
MINIONPROBE_TIMEOUT_SECONDS=150
```

Then run the full four-step live demo:

```bash
.venv/bin/minionprobe demo --live
```

- Works with any OpenAI-compatible model that supports native tool calls—never send a DeepSeek key to the default OpenAI URL.
- Never commit `.env`, and review generated traces in `reports/` before sharing.
- The Ollama and Cortensor entries in `.env.example` are sample configs only.

## Regression contracts

[Offline YAML](suites/default_regression.yaml) includes fault injection. [Live YAML](suites/live_model_regression.yaml) runs four scenarios without synthetic faults. Relative `target_project` paths resolve beside the suite. `--target` overrides them. Ordinary steps have read tools only. An `approval_gate` step with `scratch_file` can request a fixed version probe in its own temporary directory. Only `approve_writes: true` permits creation, and the script is never run.

Built for Cortensor Hackathon #5 · [What we learned](WHAT_WE_LEARNED.md) · [MIT](LICENSE)
