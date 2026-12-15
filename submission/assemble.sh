#!/usr/bin/env bash
set -euo pipefail
dest="${1:?usage: bash submission/assemble.sh COMMUNITY_ROOT}/tools/minionprobe"
mkdir -p "$(dirname "$dest")"
mkdir "$dest"
git archive HEAD:submission/project_files/tools/minionprobe | tar -xf - -C "$dest"
git archive HEAD -- pyproject.toml .env.example .gitignore src suites examples tests \
    BUILDING_BLOCKS_TESTED.md WHAT_WE_LEARNED.md BUG_REPORTS_AND_FIXES.md | tar -xf - -C "$dest"
