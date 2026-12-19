# Reusing Skillshare and CodexBar

This is a developer experiment. Kitden ships neither binary and reads no new data.
Keep presentation, project rules and all changes in Kitden. A helper can supply
a report. It must never apply a change.

## Results on 2026-12-19

- [Skillshare 0.38.7](https://github.com/runkids/skillshare/releases/tag/v0.38.7)
  [status and diff](https://github.com/runkids/skillshare/blob/v0.38.7/skills/skillshare/references/status.md)
  found one linked skill, a missing skill and a local edit. A fourth skill existed
  only in the target. Its report said `remove` with `is_sync: false`. Keep that
  copy. This trial handles one project target in merge mode without filters.
  In a writable fixture the commands created a log and a .gitignore and updated
  an older configuration. With the current test format and writes blocked,
  both reports worked and the project stayed unchanged. Never run sync here.
- [CodexBar 0.87.0](https://github.com/steipete/CodexBar/releases/tag/v0.87.0)
  [cost command](https://github.com/steipete/CodexBar/blob/v0.87.0/docs/cli.md)
  returned zero for an empty home. After adding a synthetic record, the first
  scan had incomplete history. The next reported 12,000 tokens and an estimated
  USD 0.03. It used a local SQLite cache. Keep that cache separate. The number
  covers seven days on the host. It cannot establish a bill, quota or project
  cost. The [upstream test](https://github.com/steipete/CodexBar/blob/v0.87.0/Tests/CodexBarTests/CostUsageCodexHomeRegressionTests.swift)
  informed the input fixture.

## Run from the repository root

Use Python 3.13 or later. The report tests need no downloads.

```sh
python3 -B -m unittest experiments.engine_reuse.test_reports
```

The binary trial needs Apple silicon, macOS and sandbox-exec. Download the two
release archives into an empty temporary folder. The probe checks both SHA-256
digests before running the tools. It extracts into a separate temporary folder.

```sh
folder=$(mktemp -d)
curl -fL https://github.com/runkids/skillshare/releases/download/v0.38.7/skillshare_0.38.7_darwin_arm64.tar.gz -o "$folder/skillshare_0.38.7_darwin_arm64.tar.gz"
curl -fL https://github.com/steipete/CodexBar/releases/download/v0.87.0/CodexBarCLI-v0.87.0-macos-arm64.tar.gz -o "$folder/CodexBarCLI-v0.87.0-macos-arm64.tar.gz"
python3 -B -m experiments.engine_reuse.probe "$folder"
```

Each tool gets a fake home and no inherited credentials. The test profile
blocks the network, reads under /Users and /Volumes, and writes to the project.
The probe compares files and link targets before and after the run. It allows
up to four refreshes for this fixture. Timing can vary. This profile is for
testing only.

## Before shipping

Compare CodexBar with ccusage on the same fixtures, including an unpriced
request. Require an explicit incomplete state. Keep one source per metric.
Compare a Skillshare report with Kitden's own Kit comparison on the same team
update. Keep the helper only if it reveals useful differences Kitden misses.
Check supported platforms, isolation, distribution terms, size, updates and
privacy before packaging. The app must work without either helper.
