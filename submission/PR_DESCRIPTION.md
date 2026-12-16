## MinionProbe · Cortensor Hackathon #5

[Source and quickstart](https://github.com/erick785/minionprobe) · [Demo (61s)](https://x.com/yerick785/status/2133105259786760336) · Model: deepseek-flash · MIT

MinionProbe helps OpenMinion builders catch configuration mistakes and verify a repair. A read-only agent inspects a project. A second agent can submit one local proposal ID to the SDK's approval callback. The CLI compares hashes after refusal, then verifies the backup, replacement and static re-check after approval.

### Reproduce from this checkout

```bash
cd tools/minionprobe
uv venv --python 3.13 .venv
uv pip install --python .venv/bin/python -e ".[dev]"
.venv/bin/minionprobe demo --mock
.venv/bin/pytest -v
```

The local HTTP mock exercises the 0.1.27 SDK and passed 7/7 scenarios. DeepSeek Flash passed 4/4 live cases, including a two-turn SQLite session and both decisions on temporary files. For interactive use, copy the sample to a temporary directory and run `.venv/bin/minionprobe patch "$work/project"` after configuring the model.

[Building blocks tested](https://github.com/erick785/minionprobe/blob/main/BUILDING_BLOCKS_TESTED.md) · [What we learned](https://github.com/erick785/minionprobe/blob/main/WHAT_WE_LEARNED.md) · [Reproductions](https://github.com/erick785/minionprobe/blob/main/BUG_REPORTS_AND_FIXES.md)

Upstream contributions cover Python 3.14 tool annotations ([#1188](https://github.com/openminion/openminion/issues/1188), [PR #1190](https://github.com/openminion/openminion/pull/1190)) and invalid policy modes ([#1189](https://github.com/openminion/openminion/issues/1189), [PR #1191](https://github.com/openminion/openminion/pull/1191)).
