<div align="center">
  <div style="display: inline-flex; align-items: center; gap: 12px;">
    <img src="assets/urgithub.svg" width="64" alt="URGithub icon">
    <h1 style="margin: 0;">URGithub</h1>
  </div>
</div>

### A lightweight, security-first Git repository manager for your local machine.

URGithub **discovers and scans local repositories, synchronizes clean repositories, and pushes only validated commit SHAs** to their configured remotes. It records each run and produces an HTML activity report.

No cloud service. No third-party Python runtime dependencies. Dirty-worktree auto-commit, push-all-branches and shutdown-triggered pushing are deliberately disabled until their validation paths are complete.

[![Python tests](https://github.com/learnerforge/push-to-github/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/learnerforge/push-to-github/actions/workflows/tests.yml)
[![CodeQL](https://github.com/learnerforge/push-to-github/actions/workflows/codeql.yml/badge.svg?branch=main)](https://github.com/learnerforge/push-to-github/actions/workflows/codeql.yml)
[![Secret Scan](https://github.com/learnerforge/push-to-github/actions/workflows/secret-scan.yml/badge.svg?branch=main)](https://github.com/learnerforge/push-to-github/actions/workflows/secret-scan.yml)
![Python](https://img.shields.io/badge/Python-3.11%E2%80%933.15-blue)
[![License](https://img.shields.io/github/license/learnerforge/push-to-github)](LICENSE)

</div>

---

## The problem

You keep dozens of Git repositories on your own machine — side projects, work repos, AI experiments, scripts. Then you spend hours every week doing the same things by hand:

- forgetting which folders are even Git repos,
- editing a file and leaving it uncommitted for days,
- accidentally pushing a `.env` with real keys in it,
- getting a conflict because someone else pushed while you were working,
- losing track of whether your local copy even matches GitHub.

URGithub exists to make that entire category of work **automatic and safe** — and then show you exactly what it did.

## The solution

**URGithub is the safety layer between your filesystem and GitHub.**

It monitors your `repos in github` workspace with bounded polling, discovers repositories, performs bounded repository and security inspection, blocks incomplete or unsafe scans, fast-forwards eligible clean repositories, pushes only previously created and validated commits, and writes a human-readable HTML report.

```
DISCOVER → SCAN → VALIDATE → FAST-FORWARD SYNC → EXACT-SHA PUSH → REMOTE VERIFY → JOURNAL → REPORT
```

Startup, scheduled, file-change and manual triggers enter the shared runner and safety gates. The shutdown trigger is intentionally a safe skip: it performs no repository operation. Normal pushes require a complete working-tree and outgoing-history scan, exact-SHA push refspecs, state revalidation and remote-ref verification.

> **The four rules**
> | Rule | Meaning |
> |------|---------|
> | **Rule 0** | No registration → no operations. Only `--setup` runs first. |
> | **Rule 1** | No scan → no sync. The sync engine only touches repos scanned in the current run. |
> | **Rule 2** | Every run produces `report.html` — success, failure, and nothing-changed alike. |
> | **Rule 3** | Trigger type does not matter. Startup, timer, manual and future triggers all call the same entry point. |

**Platform support:** core tests run on **Windows, Linux and macOS**. The interactive GUI has not completed visual/runtime testing. Windows Task Scheduler and Windows notifications are Windows-only; on Linux/macOS, use your own `cron` / `systemd` / `launchd` to call `python3 urgithub.py --run scheduled` — see [SETUP.md](SETUP.md). Shutdown-triggered pushing is disabled.

---

<!--
  DEMO GIF — 30–60 seconds, top of the page (docs/URGITHUB-TASKS.md, item A6):
  <img src="docs/screenshots/demo.gif" alt="URGithub demo" width="720">
-->

## Quick Start

URGithub runs the moment you have Python, Git and GitHub CLI — three commands, nothing else.

### 1. Clone the repository

Works on **Windows, Linux and macOS**:

```bash
gh repo clone learnerforge/push-to-github
cd push-to-github
```

### 2. Run the setup wizard

```bash
# Linux / macOS
python3 urgithub.py --setup
```

```powershell
# Windows (PowerShell / CMD)
python urgithub.py --setup
```

The setup wizard will:

1. Check Python
2. Check Git
3. Check GitHub CLI
4. Verify GitHub authentication
5. Verify repository permissions
6. Check the selected workspace
7. Create the URGithub directory structure
8. Register the installation
9. Create the initial configuration
10. Prepare URGithub for its first run

### 3. Start URGithub

```bash
# Linux / macOS
python3 urgithub.py
```

```powershell
# Windows (PowerShell / CMD)
python urgithub.py
```

> For the complete installation, configuration, scheduling, security,
> troubleshooting, and first-run guide, see **[`SETUP.md`](SETUP.md)**.

> **Windows tip:** register, install the scheduled tasks and run the first sync
> in one command with `python urgithub.py --setup-all`.

---

## Features

| | |
|---|---|
| ◆ **Automatic discovery** | Finds every repo under `repos in github\` and reconciles it against `gh repo list`. On the first run it **clones your entire GitHub account** — private repos and forks included (unless `skip_forks`). |
| ▲ **Secret detection** | Scans configured filename/content patterns and outgoing commit history. Findings, incomplete coverage and uninspectable outgoing blobs block push. This is pattern-based detection, not a guarantee that every secret is found; outgoing binary/non-UTF-8 blobs and Git LFS pointers block push until inspected; existing/baseline binary files are not text-scanned. Credentialed HTTPS URLs are stripped before clone/rename operations and persistence. |
| ⟳ **Automatic sync** | Fetch → fast-forward-only integration → exact-SHA push of an existing, fully validated clean commit → remote-ref verification. Dirty-worktree auto-commit is disabled. Never `reset`, `--force`, `rebase` or `clean`. |
| ⇉ **Divergence protection** | If the local and remote histories diverged, the repo is **blocked** instead of clobbered. You review, you decide. |
| ▤ **HTML reports** | A dark, GitHub-themed activity report after **every** run — cards, timeline, per-repo details, and per-file last-commit dates. |
| ◷ **Startup / scheduled** | Windows Task Scheduler runs it at logon and on a repeating timer. Shutdown-triggered pushing is disabled. |
| ✎ **File-change triggering** | A bounded polling watcher fires only after a complete snapshot and quiet period; incomplete snapshots pause automatic triggers. |
| ▣ **Repository quarantine** | Repos confirmed deleted on GitHub are moved to `deleted repos\` — never silently deleted, and only with your confirmation. |
| ◈ **No third-party deps** | Pure Python standard library. No `pip install`, no build step, no daemon. |
| ≣ **Full audit trail** | Every action journaled to an append-only JSONL file with before/after SHAs. |

## How a run works

```
registration gate → lock (stale after 15 s) → journal run-start → light env check
→ DISCOVER   (scan repos in github\, reconcile with `gh repo list`,
              clone missing, adopt renames, staged quarantine)
→ SCAN       (23-point inspection per repo → ScanResult)
→ VALIDATE   (secrets gate · size gate · divergence gate · reachability gate —
              stop that repo, continue others)
→ SYNC       (fetch → fast-forward-only pull)
→ PUSH       (only validated full SHA; dirty auto-commit is blocked)
→ JOURNAL    (every action with before/after SHAs)
→ REPORT     (report.html, atomic write + archive — Rule 2)
→ SHOW       (interactive → browser · background → toast · shutdown → never)
→ journal run-end → release lock
```

### When a repo is **not** pushed

| Situation | Result |
|-----------|--------|
| Secret files found (`block_on_secrets`) | `blocked: secrets` — by filename pattern **and** file content |
| File larger than `limits.max_file_mb` | `blocked: oversize files` |
| Local ahead **and** remote ahead | `blocked: divergence` |
| Remote unreachable | `blocked: remote unreachable` |
| Repo read-only or permission check fails (`gh api` → `READ` / `UNKNOWN`, e.g. 404) | No auth pre-block (since 0.1.1) — a real push failure reports as `failed` |
| No `origin` remote | `blocked: no remote configured` |
| Folder missing / not a git repo / quarantined | `blocked: missing` |
| Dirty tree + `auto_commit` off | `skipped` (never silently commits) |
| Dirty tree + `auto_commit` on | `blocked` (staged-index validation is not implemented) |
| Fetch / `git add` / commit / push fails | `failed` (journaled with the reason) |

Every case is journaled and visible in `report.html`. Repos that pass are still pushed — one bad repo never blocks the others.

---

## The Git Activity Report

Every run — success, failure, or nothing-changed — writes `report.html` to `<base>\urgithub\.urgithub\reports\` (atomic write, timestamped archive, pruned after 90 days). Dark GitHub theme:

- **Header** — run time · trigger · duration · run ID · outcome
- **7 stat cards** — Pushed · Cloned · Renamed · Initialized · Removed · Failed · Events, each with its own accent color
- **Activity timeline** — icon-chip rows (P/C/I/R/D/X/B/-) with mono timestamps, repo names, details, and `↗` links to GitHub
- **Details** — per-repo blocks with action badge, `before → after` SHAs, A/M/D/R changed-file chips, and "Open on GitHub ↗"
- **All repositories** — a live re-scan showing registry status, **branch**, and CLEAN/DIRTY/UNINIT
- **Files & Last Commit** — per-file "committed at" dates, GitHub file-browser style (newest first, `uncommitted` for untracked)
- **Security & Size** and **Environment Drift** — only when findings exist

<!-- Sample report: <a href="docs/sample-report.html">View a sample report ↗</a> (generate + commit it — docs/URGITHUB-TASKS.md, item A7) -->

---

## Requirements

URGithub supports **Windows, Linux, and macOS** for its core functionality.

| Requirement        | Version / Details                                    |
| ------------------ | ---------------------------------------------------- |
| Python             | **3.10+**                                            |
| Python GUI         | `tkinter` required for the wizard and Control Center |
| Git                | Installed and available in `PATH`                    |
| GitHub CLI         | `gh` installed and authenticated                     |
| GitHub permissions | Authentication with the required repository access   |

> **Windows users:** Windows 10 or Windows 11 is required for Windows-specific integrations such as Task Scheduler and Windows notifications. Shutdown-triggered pushing is disabled.

## Platform Support

| Feature                     | Windows 10/11 |     Linux    |     macOS    |
| --------------------------- | :-----------: | :----------: | :----------: |
| Repository engine           |       ✓       |       ✓      |       ✓      |
| Registration wizard         |       ✓       |       ✓      |       ✓      |
| Control Center GUI          |       ✓       |       ✓      |       ✓      |
| File watcher                |       ✓       |       ✓      |       ✓      |
| Resident scheduler          |       ✓       |       ✓      |       ✓      |
| Task Scheduler integration  |       ✓       |       —      |       —      |
| Startup scheduling          |       ✓       | cron/systemd | launchd/cron |
| Scheduled synchronization   |       ✓       | cron/systemd | launchd/cron |
| Shutdown push (disabled)   |       —       |       —      |       —      |
| Windows toast notifications |       ✓       |       —      |       —      |

## Installing the tools (from scratch)

```powershell
# 1. Git
winget install Git.Git            # or https://git-scm.com/download/win

# 2. GitHub CLI
winget install GitHub.cli         # or https://cli.github.com/

# 3. Restart the terminal so PATH updates, then verify both are visible
git --version                     # → git version 2.xx
gh --version                      # → gh version 2.xx

# 4. Authenticate gh (browser / device flow). Pick "GitHub.com" → "HTTPS"
gh auth login
gh auth status                    # ✓ Logged in ... Token scopes: ... 'repo' ...
```

---

## Usage

```
python urgithub.py [options]
```

| Command | What it does |
|---------|--------------|
| `--setup` | One-time registration wizard |
| `--setup-all` | Full setup in one command: register (if needed) + install supported startup/timer tasks + first run + status |
| `--startup` | Startup trigger — full pipeline (discover → scan → validate → sync → report) |
| `--scan` | Manual scan only — never syncs |
| `--sync` | Manual full sync — always discovers, scans and validates first |
| `--shutdown` | Safe skip; performs no repository operation while the validated shutdown flow is unavailable |
| `--status` | Registration + managed-repo status |
| `--verify` | Verify every registry entry (folder + git + origin) |
| `--repos` | List managed repositories |
| `--report` | Regenerate `report.html` from a fresh scan |
| `--run <trigger>` | Run any trigger by name (see **Triggers**) |
| `--config [KEY [VALUE]]` | Get/set a config value by dotted key |
| `--schedule [install\|uninstall\|status]` | Manage Windows Task Scheduler tasks |
| `--watch` | Run the file-change watcher (blocks) |
| `--tray` | Open the control panel GUI |
| `--forget NAME` | Remove one repository from the registry (folder left on disk) |
| `--prune` | Remove all stale registry entries (missing / quarantined / deleted) |
| `--yes` | Skip confirmation prompts for `--forget` / `--prune` |
| `--version` | Show version |

## Triggers

| Trigger | When it fires | Notes |
|---------|---------------|-------|
| `startup` | Windows logon (scheduled task) or `--startup` | Full pipeline |
| `shutdown` | Manual/legacy trigger | Safe skip; no Git command or push |
| `scheduled` | `every_hours` / `every_minutes` repeating task | Epoch-aligned interval boundaries |
| `at_time` | A specific time daily | Rolls to tomorrow if the time has passed |
| `file_change` | Debounced change under `repos in github\` | Ignores `.git` internals |
| `manual` | `--run manual`, launchers, or control panel | — |
| `manual_scan` / `manual_sync` | Control panel buttons | Interactive → opens the report in the browser |
| `event_hook` | *(roadmap)* webhook/email | Same entry point |

**Rule 3:** triggers never bypass mutation safety. The shutdown trigger records a safe skip and performs no Git mutation. Normal pushes require complete scans and exact-SHA revalidation.

---

## Configuration

`config.json` lives at `<base>\urgithub\.urgithub\config.json`. Defaults (any omitted key deep-merges over these):

```jsonc
{
  "github_owner": "auto",            // "auto" = your gh login
  "clone_missing_repos": true,       // clone missing repos; also clones ALL repos on the first run
  "skip_forks": false,               // true = exclude forks from the first-run clone-all

  "commit_policy": {
    "auto_commit": false,            // dirty-tree auto-commit is currently blocked pending index validation
    "message_prefix": "sync:"
  },

  "push": {
    "push_all_branches": false,
    "timeout_seconds": 60
  },

  "shutdown": {
    "enabled": true,
    "quick_push": false,
    "timeout_seconds": 30,           // retained for compatibility; shutdown push is disabled
    "open_report": false
  },

  "report": {
    "auto_open": true,               // interactive runs open the browser
    "archive": true,                 // keep timestamped report-*.html copies
    "archive_keep_days": 90,
    "show_files": true,              // Files & Last Commit section (per-file commit times)
    "files_max": 500                 // per-repo file cap in that section (0 disables)
  },

  "security": {
    "block_on_secrets": true,
    "patterns": [".env*", "*.pem", "*.key", "credentials.json", "secrets.json", "*.p12"],  // filename matches
    "content_patterns": [            // regex over file content
      "-----BEGIN [A-Z ]*PRIVATE KEY-----",
      "gh[opsur]_[A-Za-z0-9]{20,}",
      "AKIA[0-9A-Z]{16}",
      "AIza[0-9A-Za-z\\-_]{35}",
      "xox[baprs]-[0-9A-Za-z\\-]{10,}",
      "sk_live_[0-9A-Za-z]{20,}",
      "sk-[A-Za-z0-9_\\-]{24,}",
      "(?i)(api[_-]?key|secret|password|passwd|access[_-]?token)\\s*[:=]\\s*['\"][^'\"]{8,}['\"]"
    ],
    "allow_files": [],               // globs excluded from BOTH checks (false-positive escape hatch)
    "max_scan_bytes": 1048576        // per-file content scan cap
  },

  "limits": {
    "max_file_mb": 100,              // GitHub hard limit — above this blocks the repo
    "warn_file_mb": 50,              // above this is flagged "large" in the report (warning only)
    "block_on_oversize": true
  },

  "deleted_repo_policy": {
    "confirm_scans": 3,              // 3 consecutive 404s before quarantine
    "confirm_days": 7,               // and at least 7 days elapsed
    "require_remote_confirmation": true,
    "require_user_confirmation": true
  },

  "notify": {
    "toast_on_failure": true,
    "email": { "enabled": false, "smtp": "", "recipients": [] },
    "webhook": { "discord": "", "slack": "", "github_actions": false }
  },

  "triggers": {
    "startup": true,
    "shutdown": false,
    "every_hours": 3,                // 0 disables
    "every_minutes": 0,              // wins over every_hours when > 0
    "at_time": null,                 // "HH:MM", e.g. "21:15"
    "file_change": true,
    "manual": true
  }
}
```

Edit with `python urgithub.py --config triggers.every_hours 6` or any JSON editor, then re-run `--schedule install`.

---

## Scheduling (Windows Task Scheduler)

`python urgithub.py --schedule install` creates these tasks (all pointing at absolute `python.exe` + script paths):

| Task | Schedule |
|------|----------|
| `URGithub-startup` | At user logon |
| `URGithub-scheduled` | Every N hours / minutes, or daily at `at_time` |
| `URGithub-shutdown` | Legacy task; current installer removes it because shutdown-triggered pushing is disabled |

It also **deploys the full launcher set** (`start/scan/sync/shutdown/schedule/manual.bat`) into `<base>\urgithub\Run\`.

```powershell
python urgithub.py --schedule install
python urgithub.py --schedule status    # query task state
python urgithub.py --schedule uninstall # remove all URGithub tasks
```

> The legacy SYSTEM-level shutdown task is removed by the current installer. No UAC prompt is needed for shutdown because shutdown-triggered pushing is disabled.

## Control panel & file watcher

- `python urgithub.py` (no arguments) — the **Control Center**: Dashboard / Repositories / Schedule / Settings / Logs / Help, with **Scan now** / **Sync now**, schedule status, a resident timer and a streaming log. Long-running actions are dispatched to background workers; interactive responsiveness and visual behavior still require desktop testing.
- `python urgithub.py --watch` — polls `repos in github\` every 10 s, waits 30 s of quiet (debounce), then fires the `file_change` trigger. `.git` internals are ignored so git bookkeeping never triggers spurious runs.

---

## Performance and resource limits

The following are explicit safety caps, not total-process RAM targets or performance guarantees:

- Content scan: **1 MiB per file** and **64 MiB total per repository** by default.
- Candidate enumeration: **20,000 paths** per repository.
- Outgoing history: **1,000 commits**, **5,000 changed blobs**, **64 MiB** total blob content and a wall-clock budget.
- Captured Git/GitHub output: **4 MiB per stream** in memory.
- Journal tail: **128 KiB / 1,000 lines**; UI event queue: **1,000 events**.
- Watcher snapshot: **10,000 files**, **50,000 directories**, depth **16**.
- Persistent state: **1 MiB config** and **8 MiB registry**.

A historical measurement on one 12-repository account reported approximately 42 seconds for a full scan (including a repository with 3,608 tracked files). It is not a reproducible benchmark and should not be used as a performance guarantee. A controlled RSS/CPU/I/O benchmark suite remains outstanding.

---

## FAQ

**Does it ever push something I didn't want pushed?**
No. Secrets, oversized files, divergence, unreachable remotes, missing permissions and missing remotes all **block** that repo. It never force-pushes and never does destructive `reset`/`rebase`/`clean`.

**Does it commit my changes automatically?**
Dirty-worktree auto-commit is currently blocked even if `commit_policy.auto_commit` is `true`. This guard remains until the exact staged index is independently scanned and tested.

**What if my repo gets renamed on GitHub?**
URGithub detects it and renames the local folder + registry entry automatically. GitHub is the source of truth for names.

**Where does my data live?**
In your **base location** (e.g. `D:\Data\urgithub\`) — not in this project folder. The project is just the engine. The only thing written outside the base location is `~\.urgithub\base.txt`.

**Does it work on Linux/macOS?**
Core tests run on Windows, Linux and macOS with Python 3.11–3.15. The Windows Task Scheduler integration remains Windows-only. The interactive GUI and packaged app have not yet completed visual/runtime testing; cross-platform scheduling is on the [roadmap](docs/ROADMAP.md).

---

## Roadmap

See **[`docs/ROADMAP.md`](docs/ROADMAP.md)**. URGithub remains in development; v1.0 is not released until the engineering release gates pass.

## Contributing

Bugs, ideas and pull requests are welcome. Read **[`CONTRIBUTING.md`](CONTRIBUTING.md)** before submitting changes. Start at **[`docs/ISSUE-BACKLOG.md`](docs/ISSUE-BACKLOG.md)** for current tasks. The engineering docs live in **[`docs/`](docs/README.md)**. See **[`CHANGELOG.md`](CHANGELOG.md)** for implementation updates.

## Security

- Secret detection is on by default (`security.block_on_secrets`). Anything flagged is reported and **never pushed**.
- To report a vulnerability, use GitHub's private vulnerability reporting for this repository when available. Do not post credentials, exploit details or private repository data in public issues.

## License

[MIT](LICENSE) — Copyright (c) 2026 Ganesh Bakkera

---

## Reference — layouts

**Deployed layout**

```
<base location>\urgithub\
├── logs\                 ← application.log + error.log (rotating)
├── repos in github\      ← ACTIVE managed repositories
├── deleted repos\        ← quarantined archives (never auto-deleted)
├── Run\                  ← deployed .bat launchers + NOTES.md
└── .urgithub\            ← hidden data
    ├── config.json       ← all settings
    ├── shutdown-task.xml ← legacy template; not installed
    ├── database\
    │   ├── registry.json ← repo registry (status, SHAs, quarantine state)
    │   └── journal.jsonl ← append-only event journal
    ├── reports\          ← report.html + archive\
    ├── locks\            ← run.lock (stale after 15 s)
    └── cache\ credentials\
```

**Project layout**

```
<project folder>\
├── urgithub.py            ← entry point (thin: cli.main)
├── urgithub_core\
│   ├── cli.py             ← argument handling + config/schedule/watch/tray/status commands
│   ├── runner.py          ← universal run_trigger() pipeline + gates
│   ├── discovery.py       ← registry, reconciliation, adoption, clone, quarantine, rename
│   ├── scan.py            ← 23-point inspection + validation gates
│   ├── sync.py            ← validated fast-forward + exact-SHA push
│   ├── report.py          ← report.html (dark theme) + archiving + show rules + toasts
│   ├── scheduler.py       ← Task Scheduler integration + launcher deploy + next-run math
│   ├── watch.py           ← debounced file watcher
│   ├── tray.py            ← control panel GUI
│   ├── gui.py             ← Control Center (Dashboard / Repos / Schedule / Settings / Logs / Help)
│   ├── wizard.py          ← registration wizard (GUI + console fallback)
│   ├── envcheck.py        ← registration environment checks
│   ├── config.py          ← defaults, deep-merge, locator, load/save
│   ├── paths.py           ← path derivation + ensure_all
│   ├── registry.py        ← JSON repo registry
│   ├── journal.py         ← append-only JSONL journal
│   ├── lock.py            ← PID-based run lock
│   ├── logs.py            ← rotating logging
│   ├── prompt.py          ← unified GUI/terminal confirmation funnel
│   └── gitops.py          ← non-interactive git/gh wrappers
├── Run\                   ← dev launchers (start/scan/sync/shutdown/schedule/manual.bat)
├── docs\                  ← guides + roadmap + spec/00..05
└── .gitignore
```

No third-party dependencies. No build step. `python urgithub.py` is all there is.

---

## Troubleshooting

| Symptom | Fix |
|---------|-----|
| `not registered. Run: python urgithub.py --setup` | Register once with `--setup` |
| Env check fails on GitHub auth | `gh auth login` (ensure the `repo` scope), then re-run `--setup` |
| Repo shows `blocked: divergence` | Someone else pushed; `git pull` manually and review — URGithub never force-pushes |
| Repo shows `blocked: secrets` | Remove the secret file, gitignore it, or add it to `security.allow_files`; keys inside code files are caught by `security.content_patterns` |
| Repo shows `blocked: oversize files` or incomplete scan | Remove the big file or move it to LFS; files beyond the content-scan byte cap block push even when below GitHub's hard size limit. |
| `--schedule status` empty | Run `--schedule install` first (needs registration) |
| Shutdown task absent | Expected: shutdown-triggered pushing is disabled until its validated handoff is implemented. |
| A run says `skipped — lock held` | Another run is active; the OS-managed lock is released when its owning process exits |
| Two runs fire at once | Impossible by design — the global lock serializes them; the second one exits |

### Keep repo names in sync with GitHub

GitHub is the source of truth for names.

- **Renamed on GitHub only** → URGithub detects it via `gh api` returning the new name and renames the local folder + registry entry automatically.
- **Renamed locally only** → URGithub adopts it: on the next run it reads the folder's `origin`, matches it to the existing registry entry (whose path is gone), and reuses that entry — updating the path, no duplicate clone, no quarantine. Then just `gh repo rename NewName --repo owner/OldName` on GitHub to match.
- Leftover ghost entries (from manual moves) can be dropped with `--forget NAME` or bulk-cleaned with `--prune`.
