# Three-minute live recording

Before recording, install from the [quickstart](../README.md). Copy `.env.example` to `.env` if needed and edit it off camera. Choose an endpoint with native tool calls. Rehearse first. Timing depends on model latency. Never show keys, a real project or an unreviewed trace.

```bash
# For a DeepSeek key in .env (OPENAI_API_KEY)
export MINIONPROBE_PROVIDER=openai OPENAI_BASE_URL=https://api.deepseek.com/v1
export MODEL_NAME=deepseek-flash MINIONPROBE_TIMEOUT_SECONDS=150
work=$(mktemp -d)
cp -R examples/broken_agent_project "$work/project"
mp=.venv/bin/minionprobe
```

**0:00–0:45 · Show the model, four codes and one database.** Stop if the verdict says Static Fallback.

```bash
"$mp" version
"$mp" diagnose "$work/project" --trace "$work/diagnosis.jsonl"
```

**0:45–1:25 · Review the fields and answer n.** The CLI should exit 5 and show matching hashes.

```bash
"$mp" patch "$work/project" --trace "$work/reject.jsonl" || test "$?" -eq 5
```

**1:25–2:05 · Answer y to the new proposal.** Show the changed hash, private backup and HEALTHY re-check.

```bash
"$mp" patch "$work/project" --trace "$work/approve.jsonl"
```

**2:05–3:00 · Show live regression results.** Highlight the resumed session and scratch approvals. Report the actual result.

```bash
"$mp" regress suites/live_model_regression.yaml --target "$work/project" --trace "$work/live.jsonl"
head -n 14 reports/regression_report.md
```

For a single command with scripted decisions, run `.venv/bin/minionprobe demo --live`. Describe those decisions as scripted.
