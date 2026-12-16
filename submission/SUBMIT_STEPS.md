# Prepare the community checkout

Run from the committed MinionProbe root. The overlay in `submission/project_files/` supplies community metadata. The assembler adds the pinned package, tests, suites, synthetic fixture and evidence from the same commit. It refuses to overwrite an existing directory.

```bash
stage=$(mktemp -d)
bash submission/assemble.sh "$stage"
cd "$stage/tools/minionprobe"
uv venv --python 3.13 .venv
uv pip install --python .venv/bin/python -e ".[dev]"
.venv/bin/minionprobe demo --mock
.venv/bin/pytest -v
```

The live demo video URL (`https://x.com/yerick785/status/2133105259786760336`) and live model (`deepseek-flash`) are populated in the submission drafts and community README. Assemble into a fresh community checkout on the developer branch. Check the staged files, including the synthetic sessions database and `.env.example`. Exclude credentials, reports and backups. Follow the current upstream project registry convention. The assembler does not push or open a PR.
