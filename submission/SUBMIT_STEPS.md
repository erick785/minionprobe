# One-Click Assembly Guide for `cortensor/community-projects` PR

Once the owner has recorded the 1–5 minute live-model demo video and provided `{{DEMO_VIDEO_URL}}` (and optional `{{DORAHACKS_BUIDL_URL}}` / `{{LIVE_MODEL_USED}}`):

1. Replace `{{DEMO_VIDEO_URL}}`, `{{DORAHACKS_BUIDL_URL}}`, and `{{LIVE_MODEL_USED}}` in:
   - `submission/PR_DESCRIPTION.md`
   - `submission/project_files/tools/minionprobe/README.md`
   - `submission/DORAHACKS_SUBMISSION.md`
2. Assemble and push branch `dev-erick785` on the pre-created fork `https://github.com/erick785/community-projects`:
   ```bash
   gh auth switch -u erick785
   TMP_CP=$(mktemp -d /tmp/cortensor-cp-XXXXXX)
   git clone https://github.com/erick785/community-projects.git "$TMP_CP"
   cd "$TMP_CP"
   git checkout -b dev-erick785
   mkdir -p tools/minionprobe
   cp -r /Users/chenxuc/orca/workspaces/minionprobe/minionprobe-sprint/submission/project_files/tools/minionprobe/* tools/minionprobe/
   cp -r /Users/chenxuc/orca/workspaces/minionprobe/minionprobe-sprint/{pyproject.toml,.env.example,.gitignore,BUILDING_BLOCKS_TESTED.md,WHAT_WE_LEARNED.md,BUG_REPORTS_AND_FIXES.md,src,suites,examples,tests} tools/minionprobe/
   git add tools/minionprobe
   git commit -m "[Hackathon #5] feat(tools): add minionprobe (v0.1.0, MIT, openminion==0.1.27)"
   git push -u origin dev-erick785
   gh pr create -R cortensor/community-projects --base main --head erick785:dev-erick785 \
     --title "[Hackathon #5] feat(tools): add minionprobe (v0.1.0, MIT, openminion==0.1.27)" \
     --body-file /Users/chenxuc/orca/workspaces/minionprobe/minionprobe-sprint/submission/PR_DESCRIPTION.md
   ```
3. Paste `submission/DORAHACKS_SUBMISSION.md` into the DoraHacks Hackathon #5 BUIDL form.
