# MinionProbe

**Inspect an OpenMinion project, approve a specific repair and verify the result.**

[Source and setup](https://github.com/erick785/minionprobe) · [Official PR (#217)](https://github.com/cortensor/community-projects/pull/217) · [Video (61s)](https://x.com/yerick785/status/2133105259786760336) · Live model: deepseek-flash

A typo in an approval policy can silently change how an agent behaves. MinionProbe checks the original configuration, snapshots local SQLite databases and summarizes trace issues. The OpenMinion 0.1.27 agent uses read tools to produce a typed verdict. A separate write tool accepts one proposal ID. The operator can reject the repair and compare hashes, or approve a backed-up change and inspect the re-check.

Run `minionprobe demo --mock` after setup to reproduce four fixture findings, both approval decisions and seven offline regression cases. `minionprobe demo --live` uses a configured model and four regression cases without synthetic faults.

[SDK evaluation](https://github.com/erick785/minionprobe/blob/main/BUILDING_BLOCKS_TESTED.md) · [Feedback](https://github.com/erick785/minionprobe/blob/main/WHAT_WE_LEARNED.md) · [Reproducers and upstream PRs for #1188 and #1189](https://github.com/erick785/minionprobe/blob/main/BUG_REPORTS_AND_FIXES.md)
