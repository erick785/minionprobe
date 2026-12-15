# MinionProbe

Find broken OpenMinion settings, review a proposed repair, then prove what changed. The CLI checks the file hash after a refusal and verifies both the backup and the repaired configuration after approval.

**[3-minute recording guide](submission/RECORDING.md)** · Live video awaiting publication · [SDK evidence](BUILDING_BLOCKS_TESTED.md) · [Upstream fixes](BUG_REPORTS_AND_FIXES.md)

```bash
git clone https://github.com/erick785/minionprobe.git
cd minionprobe
uv venv --python 3.13 .venv
uv pip install --python .venv/bin/python -e ".[dev]"
.venv/bin/minionprobe demo --mock
.venv/bin/pytest -v
```

**Verified locally** on Python 3.13.5 and `openminion==0.1.27`. The local HTTP mock passed **7/7** scenarios. Pytest passed **32 tests** and skipped the Python 3.14-only repro. The [DeepSeek Flash run](BUILDING_BLOCKS_TESTED.md#deepseek-verification) passed **4/4 live cases**.

| Demo step | Result on the disposable fixture |
|---|---|
| Diagnose | Four findings, one synthetic SQLite database checked |
| Reject | SHA-256 prefix unchanged at `62c37121ff9b` |
| Approve | Backup verified, new prefix `4b37f622db41`, static checks healthy |
| Regress | Tool use, typed output, session resume, deny/allow, Unicode and HTTP 500 |

## Try a project

```bash
.venv/bin/minionprobe diagnose examples/broken_agent_project --static-only
work=$(mktemp -d)
cp -R examples/broken_agent_project "$work/demo space"
.venv/bin/minionprobe patch "$work/demo space" --mock
```

The last command prompts in a terminal. Review the target and JSON merge before answering. A refusal exits **5**. For scripts, `--reject` or `--approve` chooses the decision explicitly. The four-step demo scripts both decisions in a temporary copy that is removed on exit.

- **Read scope.** Static checks inspect the selected config, database snapshots and up to 50 JSONL files. Symlinks and pending WAL or rollback journals can prevent inspection. Close writers and retry skipped files. Healthy means the local checks passed. It does not test credentials or endpoint reachability.
- **Write scope.** The model supplies a one-use proposal ID. MinionProbe checks the path and original SHA-256, validates the proposed JSON, creates a unique private backup beside the file and uses atomic replacement. Pause other writers before patching. Approval also authorizes clearing listed inline keys. Set the corresponding environment variables first. The backup contains the old secrets. Keep it private.
- **Failure handling.** Patch exits 2 for invalid input, 3 for unreadable JSON, 4 for findings without a valid repair, 5 for refusal and 6 for unverified execution or re-check. Inspect the target and backup before retrying. Diagnosis reports project health separately from command success. After both tools run, an invalid verdict can trigger one explicitly labeled, tool-free synthesis retry. `Static Fallback` means no model verdict passed validation. Demo treats fallback as failure.

## Live inference

Copy `.env.example` to `.env` in the current directory and edit it. Set `OPENAI_API_KEY`, `OPENAI_BASE_URL` and `MODEL_NAME` for an endpoint supporting native tool calls and structured replies. CLI overrides take precedence over shell variables, then the selected `--env-file` or current directory's `.env`. Ollama and Cortensor have configuration examples only.

For [DeepSeek](https://api-docs.deepseek.com/), put its key in the local `OPENAI_API_KEY` field and set these overrides together before running. Never send a DeepSeek key to the default OpenAI URL.

```bash
export MINIONPROBE_PROVIDER=openai
export OPENAI_BASE_URL=https://api.deepseek.com/v1
export MODEL_NAME=deepseek-flash
export MINIONPROBE_TIMEOUT_SECONDS=150
.venv/bin/minionprobe demo --live
.venv/bin/minionprobe regress suites/live_model_regression.yaml --target examples/broken_agent_project
```

Live requests send prompts and tool observations to the configured provider. Use sanitized projects. The isolated SDK home contains runtime credentials and SQLite sessions until cleanup. Markdown/JSON reports and append-only JSONL traces go to `reports/`. Review identifiers and paths before sharing.

## Regression contracts

[Offline YAML](suites/default_regression.yaml) includes fault injection. [Live YAML](suites/live_model_regression.yaml) runs four scenarios without synthetic faults. Relative `target_project` paths resolve beside the suite. `--target` overrides them. Ordinary steps have read tools only. An `approval_gate` step with `scratch_file` can request a fixed version probe in its own temporary directory. Only `approve_writes: true` permits creation, and the script is never run.

Built for Cortensor Hackathon #5 · [What we learned](WHAT_WE_LEARNED.md) · [MIT](LICENSE)
