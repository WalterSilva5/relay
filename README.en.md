> 🇧🇷 [Portuguese version](README.md) — the Portuguese README is the default.

# Relay

Desktop application for project management, work journaling, and study tracking — a **Tauri v2** shell (Electron as fallback) around the **React** web UI (`local-client/webui`), with a **Python sidecar** (FastAPI + SQLite + AI + transcription) and an embedded REST API for integration with AI agents.

> 📷 Screenshots show the React UI in the app (Tauri/Electron), 1440×900 — see [Screenshots](#screenshots). The old Qt GUI images remain in `local-client/docs/screenshots/` for historical reference.

## What it is

Relay is a local tool for developers who want to organize their daily work, manage tasks on a kanban board, track their studies, and integrate AI agents into their development workflow. Everything runs locally — no external server, no account, no internet dependency.

The product has two layers (see [ADR-0001](docs/adr/0001-electron-unificacao.md)):

- **Electron** (`electron/`) — thin shell: window, tray, single instance, autostart, global shortcut, notifications, screen capture, and auto-update. It does not reimplement product logic.
- **Tauri v2** (`desktop-tauri/`) — primary desktop shell; **Electron** (`electron/`) is the fallback: window, tray, single instance, autostart, global shortcut, notifications, and auto-update.
- **Python** (`local-client/`) — owns the API, SQLite, assistant, transcription (parec + faster-whisper), Obsidian/LAN sync, and backup. Runs as the shell sidecar or standalone (headless).

### Key differentiators

- **Fully local**: data in SQLite, native desktop GUI, no cloud
- **Assistant**: internal AI agent (LangGraph) with a configurable provider (LM Studio, opencode) that acts on the board
- **Cronista**: records meetings/study sessions, transcribes locally with Whisper, and summarizes with AI (the former wsi-cronista project, now integrated)
- **Agent API**: AI agents create tasks, move them on the board, log code reviews, and generate reports — all via REST
- **Ready-made skills**: 18 installable skills that teach agents how to use Relay (including `relay-todos`)
- **Day-focused TODOs**: numeric priority, `RTD-XXXXXX` codes, details, For Today, reminders, and daily note in one place
- **Reminders and routine**: scheduled reminders (lunch, end-of-day wrap-up), guided day closing, and TODO-summary notifications
- **LAN sync**: mirror the workspace across computers on the same network, with automatic discovery, per-computer password, and backup before overwrite
- **Isolated workspaces**: each workspace has its own database, letting you separate personal from professional projects
- **Obsidian sync**: synchronizes daily notes and tasks with your Obsidian vault
- **Integrated Pomodoro (legacy PySide GUI)**: timer on the Dashboard for focus sessions

## How to run it today

Three paths, in order of priority:

| Path | Status | Command |
|---|---|---|
| **Tauri v2** (shell + web UI) | **primary** | `cd desktop-tauri && ./relay-tauri.sh` |
| **Electron** (shell + web UI) | fallback until full parity | `cd electron && npm run dev` |
| **API + web in the browser** | primary for headless/server | `cd local-client && ./run-web.sh` |
| **PySide6 GUI** | legacy in transition | `cd local-client && ./run.sh` (or `python -m relay`) |

### 1. Electron (primary path)

```bash
# first run: creates the .venv, installs Python deps and builds the web UI
cd local-client && ./install.sh

# first run: install the shell
cd ../electron && npm install

# run
npm run dev
```

Without `ELECTRON_URL` and with no server running, `npm run dev` starts the Python sidecar itself from the dev `.venv`. To point at a server or the vite dev server already running:

```bash
ELECTRON_URL=http://127.0.0.1:9777 npm run dev
```

Variables (`RELAY_PORT`, `RELAY_PYTHON`, `RELAY_AUTOSTART`, `ELECTRON_DEV`), shortcuts and shell limits: [electron/README.md](electron/README.md).

Packaging (Linux):

```bash
cd electron
npm run pack   # dist/ folder without installer (smoke test)
npm run dist   # AppImage + .deb
```

`npm run dist` expects `local-client/dist-sidecar/relay-server`, produced by `local-client/build-sidecar.sh` (PyInstaller one-file, CPU-only). Full release/auto-update runbook: [docs/e3-packaging.md](docs/e3-packaging.md).

### 2. API + web (headless)

```bash
cd local-client
./run-web.sh                # builds the webui if missing and starts API + web
# or
python -m relay.webmain --port 9777
# or, through the classic entry point:
python -m relay --headless  # alias: --no-gui
```

API at `http://127.0.0.1:9777/api`; web UI at the root `http://127.0.0.1:9777/`.

### 3. PySide6 GUI (legacy)

```bash
cd local-client
./run.sh          # or: python -m relay
```

The Qt GUI is frozen after per-view parity (E2) and goes away after one release with a warning. The mapping of what still needs an HTTP endpoint is in [docs/e2-parity-matrix.md](docs/e2-parity-matrix.md).

### Architecture documents

- [ADR-0001 — Unification on Electron](docs/adr/0001-electron-unificacao.md)
- [E2 — PySide GUI → HTTP parity matrix](docs/e2-parity-matrix.md)
- [E3 — Packaging and release](docs/e3-packaging.md)
- [electron/README.md](electron/README.md) — variables, shortcuts, shell checklist
- [ADR-0002 — Polymarket Desk theme + Tauri v2](docs/adr/0002-tauri-desk-ui.md)
- [Tauri migration](docs/tauri-migration.md)
- [UI — rebuild plan and design system](docs/ui-rebuild-plan.md)
- [docs/prints/README.md](docs/prints/README.md) — current Electron screenshots

## Installation with an AI agent

You can ask an AI agent (Claude Code, Cursor, etc.) to install Relay end-to-end. This section has everything the agent needs: the prerequisites to install and the exact steps. A one-line prompt to kick it off:

> Read the "Installation with an AI agent" section of the README at https://github.com/WalterSilva5/relay.git, install the prerequisites for my OS, clone the repo, run `local-client/install.sh`, run `npm install` and `npm run dev` inside `electron/`, then explain how to use the app.

### Prerequisites the agent must install

Install these **system packages** first. The Python libraries are handled by `install.sh` inside a virtualenv — do **not** install them globally.

| Dependency | Why | Required |
| --- | --- | --- |
| **git** | clone the repository | yes |
| **Python 3.10+** (with the `venv` module) | sidecar: API, AI, transcription | yes |
| **Node.js 18+ and npm** | web UI build and Electron shell | yes (Electron shell) |
| **pulseaudio-utils** (`parec` / `pactl`) | system-audio capture for Meetings / Transcriptions | Linux, for meetings |

Install per OS:

```bash
# Debian / Ubuntu
sudo apt update && sudo apt install -y git python3 python3-venv python3-pip pulseaudio-utils nodejs npm

# Arch / Manjaro
sudo pacman -S --needed git python nodejs npm libpulse

# Fedora
sudo dnf install -y git python3 python3-pip nodejs npm pulseaudio-utils

# macOS (Homebrew)
brew install git python node

# Windows (winget) — native install; meeting recording needs Linux/WSL2
winget install Git.Git Python.Python.3.12 OpenJS.NodeJS
```

> **Meetings / Transcriptions** capture system audio through PulseAudio's `parec` — a **Linux** feature. Without `pulseaudio-utils` the rest of the app still runs; only recording is disabled.
>
> **AI features** (assistant, meeting copilot, image/screen context) need an OpenAI-compatible provider configured in **Settings** (e.g. LM Studio locally, or a paid endpoint). Reading images/screenshots as meeting context requires a **vision-capable** model.

### Steps

The agent should:

1. Install the prerequisites above for the user's OS.
2. Clone the repository: `git clone https://github.com/WalterSilva5/relay.git`
3. Run the installer from `local-client/`: **`./install.sh`** (Linux/macOS) or **`.\install.ps1`** (Windows/PowerShell) — creates a `.venv`, installs the Python deps (`pip install -e .`), validates, and builds the web UI when `npm` is present.
4. Install the shell: `cd desktop-tauri && npm install` (Tauri; requires Rust/WebKitGTK).
5. Run: `./relay-tauri.sh` in `desktop-tauri/`. Tauri starts the Python sidecar and opens the web UI; the API serves at `http://127.0.0.1:9777/api`.
   - Fallback: `cd electron && npm install && npm run dev`.
6. Open **Settings** and configure an AI provider (base URL, model, API key) to enable the assistant and the meeting copilot.
7. On the **Skills** tab, install the skills into the user's project directory — they teach the agent how to use the Relay API to create tasks, document progress, and generate reports.
8. *(Optional)* Package it: `cd electron && npm run dist` (AppImage + .deb) — see [docs/e3-packaging.md](docs/e3-packaging.md).

## Features

### Interface and navigation (Today + 5 areas)

The app opens on `/hoje`, a daily cockpit, instead of a menu screen. The shell has a short rail with five areas:
- **Hoje** (`/hoje`): day goal, TODO metrics (done/open/overdue/total), focus with quick capture and complete/snooze, day agenda, reminders, recent meetings, code review pending items, and active project cards.
- **Trabalho** (`/board`): active project board with Board, Metrics, Roadmap, **Goals**, Daily and Sprint Planning tabs. The active sprint is chosen in the topbar and stays in sync with the board. `/trabalho` redirects to `/board`; with no active project the screen asks you to select one instead of silently opening the first.
- **Código** (`/reviews`): PR Reviews + Code Review. `/codigo` redirects to `/reviews`.
- **Gestão** (`/gestao`): per-person Reviews + 1:1 + Time. `/time` redirects to `/gestao?tab=time`.
- **Conhecimento** (`/conhecimento`): Base, Memory, Library, Studies, Skills, Guide, English and Translation in tabs; legacy routes (`/base`, `/memoria`, `/biblioteca`, `/estudos`, `/skills`, `/guia`, `/ingles`, `/traducao`) redirect to the matching tab.

The **topbar** holds persistent context: Workspace, Project and Sprint (active project is remembered per workspace and switching does not force leaving the current screen), search/actions (`Ctrl K`), **Record/Meetings** button (blue outlined at rest, red/pulsing only while recording), notification center bell, and theme. On mobile, workspace/project/sprint sit in a compact row and a bottom bar exposes the 5 areas + quick TODO capture.

- **Command palette** (`Ctrl K`, `/`, `N`): navigation, global search and quick actions — create TODO inline, open Meetings/Record and Close the day. Shortcuts `g` + `h/t/c/g/k` go to Today/Work/Code/Management/Knowledge; `R` opens Meetings.
- **Notification center** replaces floating cards: aggregates TODOs due now (complete/snooze), scheduled reminders (dismiss), day closing (opens the dialog only on user action) and coach tip (fetched on demand when opened). The day-closing dialog no longer opens by itself.
- **Lateral inspector**: board cards and TODO details open in a right-side panel while keeping board/list/filters/scroll behind; deep links `?task=CODE` and `?todo=CODE` reopen the panel and close clears the query. Card details keep comments, checklist, fields and dependencies; TODO details keep details/save/delete.
- **Legacy reachable**: `/dashboard` (overview/metrics), `/todos`, `/calendario`, `/reunioes`, `/assistente`, `/projetos`, `/goals`, `/ferramentas`, `/configuracoes` remain available from Today links, palette and shortcuts.

### TODOs, For Today, and Daily Note (`/todos`)
The old "My Day" screen was merged here; `/todos` is the workday cockpit with 3 tabs:
- **TODOs**: sortable by **priority** (`priorityNum` integer ≥ 1; lower first; duplicates allowed) or **due** (date + time; undated last). Each TODO has a public **code** `RTD-XXXXXY` (random, shown on screen and accepted by the API for agent updates), free-form **details** (context, criteria, links), and separate **date** and **time** delivery fields colored by urgency (red ≤ 1 day, yellow ≤ 4 days, light blue > 4 days). Rows and cards are colored by priority (1 red, 2–3 yellow, 4+ light blue). Includes a filter to **hide items closed more than X days ago** (default 7), explicit Complete/Reopen, Details, and Delete buttons, and reminders for timed items.
- **For Today**: TODOs due today + previous pending items, with time, priority, details, and reminders. The first board open of the day refreshes the remote board/PRs, pulls yesterday's leftovers (plan, day closing, daily entries), and builds the day plan as TODOs.
- **Daily Note**: markdown note, daily report, and activity timeline (same `/api/daily/{date}` API).
- Top of the screen: a simple **Day goal** sentence (top 3 priority TODOs in sequence) and quick metrics: **Done today**, **Open today**, **Overdue**, **Today's total**. The pending counter appears on the rail's **Hoje** item and notification center bell, refreshing immediately on every change.

### Dashboard
Tabs **Overview** and **Workspace metrics** (`/dashboard`; `/metrics` redirects to the metrics tab), reachable as a secondary view from Today and the palette. Overview has task KPIs, AI standup digest, bullet-list generator, yesterday's reports, AI usage, recent activity, and projects. Workspace metrics include weekly throughput, breakdowns by type/priority, and per-project table. Data from `/api/projects/metrics`, `/api/activity`, `/api/projects`, and `/api/ai/usage`.

### Kanban Board and Roadmap
Customizable columns, filters by priority/epic/tag/origin/assignee, sprint selector synced with the topbar, WIP limits, quick-add, and a **Move →** button. Large columns show a batch of cards and load the rest with "Show more". Clicking a card opens its detail in the **lateral inspector** (description, checklist, comments, dependencies) without losing the board; the card is deep-linkable via `?task=CODE`. The **Goals** tab lets you create/track project goals inside the board. The **Roadmap** tab draws the project as an **SVG mind map/flowchart** (project → Modules → Phases/sprints → Milestones → Next) with progress, colored statuses, zoom, and tooltips, using the same metric filters (`exclude`, `excludeDeprioritized`). Board tabs accept `?view=board|metrics|roadmap|goals|daily|planning`.

### Code Reviews
`/reviews` gathers technical reviews in two tabs:
- **PR Reviews**: builds the review document from the PR diff (`merge-base`, conflict via `merge-tree`) with verdict and checks; exports `.md` and sends it to the configured destination. `/reviews-pr` redirects to `/reviews?tab=pr`.
- **Assisted Code Review**: compares two local branches or the working tree (`merge-base` or tip-to-tip), pins SHAs/snapshot, lists files with status and `+/-`, renders structured diff with inline comments, flags deterministic risks (tests, migration/DDL, secrets, binaries, lockfiles), supports manual per-file AI review (default/security/performance/tests/architecture lenses, cache, cited-line validation), reviewer opinion, diff Q&A, incremental rounds, card/TODO linking, editable consolidated report with short PR summary and `.md` export (download or configured folder). Every AI call is manual and uses the active workspace provider. `relay/code_review.py`, `relay/code_review_ai.py` and `relay/api/ext_code_review.py`.
- API: `/api/projects/{id}/pr-reviews` (+ `/diff`, `/export.md`, `/send`, `/reopen`), `/api/projects/{id}/reviews` (+ `/export.md`, `/send`, `/reopen`), and `/api/projects/{id}/code-review` (+ `/branches`, `/sessions`, `/sessions/{sid}`, `/revision`, `/files/{fid}/diff|review`, `/comments`, `/questions`, `/report`, `/export.md`, `/attach`).

### People Management
`/gestao` unifies team follow-up in three tabs:
- **Reviews**: weekly per-person assessment in the vault format (technical/behavioural competencies, comment, evidence), with week-over-week comparison. `/reviews?tab=semanais` redirects here.
- **1:1**: people, meetings, phase checklists, notes/transcript, documents and AI plans/analyses. `/um-a-um` redirects to `/gestao?tab=1a1`.
- **Time**: weekly per-member report from the board + notes, week navigation and export. `/time` redirects to `/gestao?tab=time`.
- API: `/api/people`, `/api/people/{id}/one-on-ones` (+ docs, plan, analyse), `/api/projects/{id}/reviews` and `/api/projects/{id}/team-weekly`.

### Assistant and Proactive Coach
Internal AI assistant with per-workspace provider configuration (LM Studio, opencode, Claude Code CLI, or any OpenAI-compatible API), built with LangGraph. Reads the board, suggests priorities, creates TODOs, and comments on tasks.

**Proactive coach:** short tips shown on demand in the **Notification center** (no floating cards covering the screen). The context only considers the **active flow** (Doing/Dev Review/Dev Box/In Test/Rework), **today's TODOs**, and overdue items; backlog/refinement/ready and already-tested/verified items are future work and are not treated as stuck, avoiding generic WIP-cleanup tips. Configurable under Settings → Proactive coach; `GET /api/coach/tip`.

### Scheduled Reminders and Day Closing
- **Scheduled reminders** (Settings → Scheduled reminders): defaults **09:00** (plan the day), **12:00** (lunch break + log the morning), and **17:00** (start end-of-day wrap-up + plan tomorrow), editable per workspace. Each is valid for 2 hours after its time and fires a system notification + item in the notification center/Today with a TODO summary (open, overdue, next item).
- **Day closing**: after 18:00, Today shows a banner and the notification center an item to open the dialog (it no longer auto-opens); 3-step guided reflection (paste daily doc → questions → summary) with per-day history feeding the next day's briefing.
- API: `GET/PUT /api/settings/reminders`, `GET /api/reminders/due`, `POST /api/reminders/{id}/dismiss`, `GET /api/day-closing`, `POST /api/day-closing/questions|review`.

### LAN Sync (maestro between computers)
Settings → **Network sync**: mirror the active workspace between computers on the same network, any-to-any:
- **Automatic discovery** via UDP broadcast beacons (`45879`): peers show name, IP, active workspace, password status, and **when their data was last updated** (30s TTL).
- **Password required** on the computer providing/receiving sync: stored as PBKDF2 salt + key in `~/.relay/sync.json` (chmod 600); requests signed with HMAC-SHA256 + timestamp + nonce. Computers without a password return 403 and cannot sync.
- **Workspace snapshot** (`maestro.db` consistent copy + workspace settings/state, excluding `ai.json`, recordings/audio, and exports) served by a separate server on `0.0.0.0:9779` (only `/sync/*`); the local API stays on loopback. **Pull data** or **Push data** replaces the destination workspace after creating an automatic `.zip` backup in `~/.relay/sync-backups/`. It is a mirror, not a merge of simultaneous edits.
- Local API: `GET /api/sync/status|peers`, `PUT/DELETE /api/sync/password`, `POST /api/sync/pull|push`.

### Transcriptions (Meetings)### Transcriptions (Meetings)
Records meetings and study sessions (microphone and/or system audio via PipeWire/PulseAudio), transcribes locally with faster-whisper, and generates structured summaries with AI — meetings become key points/decisions/action items; study sessions become concepts/exercises/related topics.

The screen follows an explicit flow: **📁 Destination → 1 Prepare → 2 Record → 3 Result**.

- **📁 Destination** — the target workspace and project sit at the top: that's where the meeting and generated tasks go. Switching workspace asks for confirmation.
- **1 Prepare** — agenda/goals plus attached context (files, PDFs, images, or a screenshot; images/screens are read by a vision model), so the copilot starts already knowing what it's about.
- **2 Record** — audio sources live in a collapsible block (the Record button stays prominent). With the **live copilot**, plan, tips, actions, decisions and Q&A appear in real time, plus an "ask the meeting" box.
- **3 Result** — transcript + summary and a grouped action bar: `↻ Analyze with AI │ Document: Export/Copy │ Send to: Create tasks/Daily Note`. The summary toggles between **Markdown source and formatted preview**.
- **Automatic analysis** — when transcription finishes the report is generated on its own (with an AI provider configured); no need to click "Analyze".
- **Editable transcript** — fix the text at any time and the agent **reviews the items** automatically.
- **Manual answers** — answer the agent's questions right on the cards; it treats those answers as confirmed information and won't discard them when reprocessing.
- **Everything saved automatically** — plan/tips/actions/decisions/questions are stored with the meeting; reopening restores it exactly as it was.
- **Watch a monitor** — let the assistant periodically see a chosen screen to help solve on-screen tasks; toggleable during the meeting.
- **Import from external transcripts** — create a meeting from a Meet/Teams export (text, VTT/SRT, PDF, DOCX) and run the same analysis.
- **History** — searchable; **➕ New meeting** (starts from scratch), delete, archive and reorder; meetings are named with a date/time prefix.
- Global **Ctrl+Shift+R** shortcut.

Features migrated from the wsi-cronista project.

### Projects
Create and manage projects with a unique key (e.g., DEMO). Each project has its own board columns, tasks, labels, and metrics.

### Labels
Create labels with colors from the palette and apply them to tasks to categorize and filter. Labels are shared across projects in the same workspace.

### Metrics
Workspace metrics live in the Dashboard's **Workspace metrics** tab (totals, completed 7/30d, lead/cycle time, weekly throughput, and breakdowns), while per-project metrics live in the Board's **Metrics** tab (single contract `/api/projects/{id}/metrics/summary`, stage legend, PDF export).

### Calendar
Monthly business-day grid per workspace: monthly hour target, registered holidays, and required daily pace. Click a day to view entries and log/edit/delete hours (adds up with the Library stopwatch). API `/api/calendar`, `/api/calendar/settings`, `/api/calendar/holidays`, `/api/timelogs`; screen `/calendario`.

### Studies
Study plans with a visual roadmap, categories (Language, Framework, Certification, Concept, Course, Book), weighted topics, and sessions with hour tracking and a confidence level (1-5).

### Knowledge base
Notes/wiki (reuses `Document` type=KB) with `[[title]]` backlinks and AI Q&A over your notes (RAG-lite: keyword retrieval + cited answer). API `/api/kb/notes`, `/api/kb/ask`; screen `/base`.

### Skills
Library of 18 skills for AI agents (including `relay-todos`). Each skill is a SKILL.md file that can be installed into the project's `.claude/skills/` directory. "Install all" button for quick setup.

### Instructions
Application usage guide with 12 sections, including explanations of each screen, the workflow, the role of agents, and review tasks.

### Settings
- **Appearance**: light/dark/system/auto by schedule (18:00/06:00 defaults, configurable).
- **AI providers per workspace**: OpenAI-compatible providers, model and key isolated per workspace (`ai.json`, chmod 600).
- **Daily routine**: scheduled report and metrics PDF generation; daily AI token budget.
- **Scheduled reminders**: edit/add/remove reminders with TODO summary.
- **Network sync**: local sync password + discovered peers + Pull/Push.
- **Proactive coach**: enable/interval.
- **AI usage**, database backup (with download), and other preferences.

### General features
- Dark/light/system/auto theme with a Topbar toggle
- Notification center bell (TODOs due now, reminders, day closing and coach tip), without floating overlays covering content
- Record/Meetings highlighted in the topbar and rail: blue outlined at rest, red and pulsing while recording live
- Command/action palette (`Ctrl K`, `/`, `N`, `g`+area shortcuts) and mobile bottom navigation
- Lateral inspector with deep links (`?task=`, `?todo=`) preserving list/board context
- Isolated workspaces with separate databases; backup (with copy/restore)
- Obsidian vault sync per workspace and LAN maestro sync between computers
- Daily note, guided day closing, and scheduled report/PDF routine

## Quick Start (automated install)

Both scripts do the same thing: find Python 3.10+, create the `.venv`, install the
dependencies, validate the install, and build the web UI when `npm` is available.

**Linux / macOS**

```bash
cd local-client
./install.sh    # creates venv + installs dependencies + validates + builds the webui
./run.sh        # Qt GUI (legacy)
./run-web.sh    # API + web (headless)
```

**Windows (PowerShell)**

```powershell
cd local-client
.\install.ps1   # creates venv + installs dependencies + validates
.\run.ps1       # runs the application (optional: --port 8888)
```

> If PowerShell blocks the script, run it as:
> `powershell -ExecutionPolicy Bypass -File .\install.ps1`
>
> **Windows note:** meeting *recording* uses PulseAudio's `parec` and is Linux-only.
> Everything else works on Windows (board, AI assistant, importing Meet/Teams
> transcripts, web UI); only live audio capture is unavailable.

Or manually:

```bash
cd local-client
python3 -m venv .venv
source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -e .
python -m relay.webmain        # API + web
# or: python -m relay          # Qt GUI (legacy)
```

The application opens with:
- **Electron window** (primary) — web UI + Python sidecar; see [How to run it today](#how-to-run-it-today)
- **Qt desktop GUI** (legacy) — 10 screens in the menu (Metrics, TODOs, and Labels became Dashboard tabs)
- **REST API** — `http://127.0.0.1:9777/api` for AI agents

### Custom port

```bash
./run.sh --port 8888              # Qt GUI (legacy)
python -m relay.webmain --port 8888
RELAY_PORT=8888 npm run dev       # Electron (inside electron/)
```

### Desktop shell (Electron — primary)

The desktop shell is Electron with the React web UI (`local-client/webui`), backed
by the Python sidecar. See [ADR-0001](docs/adr/0001-electron-unificacao.md) and
[electron/README.md](electron/README.md).

```bash
cd local-client && ./install.sh   # venv + deps + webui build
cd ../electron && npm install
npm run dev                       # starts the sidecar if none is running
```

## REST API for agents

The API runs at `http://127.0.0.1:9777/api` without authentication. Main endpoints:

| Resource | Endpoints |
|---|---|
| Health | `GET /api/health` |
| Projects | `POST/GET /api/projects`, `GET /api/projects/metrics` |
| Tasks | `POST/GET /api/tasks`, `GET/PATCH/DELETE /api/tasks/{code}`, `POST /api/tasks/{code}/move` |
| Checklist | `POST /api/tasks/{code}/checklist`, `PATCH/DELETE /api/tasks/checklist/{id}` |
| Labels | `POST/GET /api/labels`, `POST/DELETE /api/labels/{id}/tasks/{task_id}` |
| Comments | `GET/POST /api/comments`, `PATCH/DELETE /api/comments/{id}` |
| Journal | `GET/POST /api/daily/{date}`, `PATCH /api/daily/{date}/report` |
| TODOs | `GET/POST /api/todos`, `GET/PATCH/DELETE /api/todos/{code|id}`, `POST /api/todos/{code|id}/snooze`, `/api/todos/pending|summary|unassigned` |
| For Today | `GET /api/today/briefing`, `POST /api/today/briefing/seen|plan`, `GET/POST /api/today/items`, `PATCH/DELETE /api/today/items/{code|id}`, `GET /api/today/due` |
| Reminders | `GET/PUT /api/settings/reminders`, `GET /api/reminders/due`, `POST /api/reminders/{id}/dismiss` |
| Routine & closing | `GET/POST /api/day-closing`, `POST /api/day-closing/questions|review`, `GET/PUT /api/daily-routine` |
| LAN sync | `GET /api/sync/status|peers`, `PUT/DELETE /api/sync/password`, `POST /api/sync/pull|push` |
| Studies | `POST/GET /api/study/plans`, `PATCH/DELETE /api/study/plans/{id}` |
| Reviews | `POST/GET /api/projects/{id}/reviews`, `POST/GET /api/projects/{id}/pr-reviews`, `GET/POST /api/projects/{id}/code-review/sessions` (+ branches, revision, diff, review, comments, questions, report, export.md, attach) |
| History | `GET /api/tasks/{code}/history` |
| Changelog | `GET /api/projects/{project_id}/changelog?days=7` |
| Activity | `GET /api/activity` |

## Skills for AI agents

| Skill | What it does |
|---|---|
| `relay-use` | Orchestrator: analyses the moment and picks which skills to use |
| `relay-run` | Start the application (GUI + API) |
| `relay-api-agent` | Teaches the agent to use the REST API |
| `relay-task-workflow` | Complete workflow: pick a task, implement, move, document |
| `relay-project-setup` | Create a project with default columns and labels |
| `relay-sprint-planning` | Plan a sprint with estimates and prioritization |
| `relay-code-review-log` | Log code reviews as comments |
| `relay-bug-triage` | Bug triage with priority and reproduction |
| `relay-daily-standup` | Generate an automatic standup report |
| `relay-tech-debt-tracker` | Log and prioritize technical debt |
| `relay-documentation-writer` | Generate documentation from code |
| `relay-daily-report` | Daily report with notes, activity, and summary (supports partial mode) |
| `relay-context-loader` | Load the full workspace context to resume work from where you left off |
| `relay-agentic-memory` | Workspace agentic memory: search, write, ingest, and query decisions |
| `relay-project-daily` | Read, filter, create, and edit the project daily log |
| `relay-goals` | Track goals with progress and countdown |
| `relay-members` | Manage assignees, assign cards, and view per-person metrics |
| `relay-todos` | TODOs, numeric priority, sorting, For Today, `RTD-XXXXXX` codes, details, reminders, and daily note |

## Screenshots

Real app screenshots (shell + web UI), 1440×900, **Polymarket Desk theme (dark navy + green)**, **Exemplo** workspace (fictional **Portal do Cliente** project, 26 tasks and demo TODOs — **no GAV workspace data**), captured on **25/12/2026**:

![Today](docs/prints/hoje.png?v=20261225)
![Dashboard](docs/prints/dashboard.png?v=20261225)
![Board kanban](docs/prints/board.png?v=20261225)
![Roadmap mind map](docs/prints/roadmap.png?v=20261225)
![TODOs](docs/prints/todos.png?v=20261225)
![For Today](docs/prints/para-hoje.png?v=20261225)
![Workspace metrics](docs/prints/metricas.png?v=20261225)
![PR Reviews](docs/prints/reviews-pr.png?v=20261225)
![Meetings](docs/prints/reunioes.png?v=20261225)
![Management](docs/prints/gestao.png?v=20261225)

Legacy Qt GUI screenshots remain in `local-client/docs/screenshots/`

<details>
<summary>Old captures (Qt GUI, legacy)</summary>

![Dashboard](local-client/docs/screenshots/dashboard-light.png)
![Board com sprints](local-client/docs/screenshots/board-light.png)
![Reuniões](local-client/docs/screenshots/reunioes-light.png)

</details>

## Project structure

```
relay/
├── electron/                  # Desktop shell (Electron): window, tray, hotkey, update
│   ├── main.js                # main process + sidecar lifecycle
│   ├── preload.js
│   ├── assets/                # icon
│   └── README.md
│
├── local-client/              # Python product (FastAPI + SQLite + AI + audio)
│   ├── relay/                 # Source code
│   │   ├── api/               # FastAPI endpoints
│   │   ├── db/                # SQLAlchemy + SQLite
│   │   ├── ai/                # Assistant (LangGraph)
│   │   ├── transcricoes/      # Recording + Whisper
│   │   ├── gui/               # PySide6 GUI (legacy; freezes after E2)
│   │   └── skills/            # Skill catalog
│   ├── webui/                 # React + Vite web UI (official UI in Electron)
│   ├── install.sh             # Install (venv + deps + webui)
│   ├── run.sh                 # Qt GUI (legacy)
│   ├── run-web.sh             # API + web (headless)
│   ├── build-sidecar.sh       # PyInstaller one-file (E3)
│   ├── pyproject.toml         # Python dependencies
│   └── docs/screenshots/      # Old screenshots (Qt GUI)
│
├── web-client/                # Web client (NestJS + Angular) — FROZEN (ADR-0001)
├── mcp/                       # MCP server for integration
├── docs/
│   ├── adr/0001-electron-unificacao.md
│   ├── e2-parity-matrix.md
│   ├── e3-packaging.md
│   └── prints/                # Current Electron screenshots
├── CLAUDE.md                  # Guide for AI agents
└── README.md
```

## Data

Data lives in `~/.relay/`:

```
~/.relay/
├── config.json                # Settings (workspaces, vault paths, theme)
└── workspaces/
    ├── default/
    │   └── maestro.db         # SQLite database for the default workspace
    └── {workspace-id}/
        └── maestro.db         # SQLite database for each workspace
```

## Requirements

- Python 3.10+ (with the `venv` module)
- Node.js 18+ and npm — web UI build and Electron shell
- git
- Operating system: Linux, macOS, or Windows (Windows via WSL2)
- Qt 6 (installed automatically with PySide6) — only needed for the legacy GUI
- `pulseaudio-utils` (`parec` / `pactl`) — Linux only, for Meetings/Transcriptions recording
- An OpenAI-compatible AI provider — optional, to enable the assistant and meeting copilot (a vision-capable model is needed to read images/screens as context)
- Packaged app: **Linux** (X11 + Wayland) at this stage; Windows later (ADR-0001)

See [Installation with an AI agent](#installation-with-an-ai-agent) for the per-OS install commands.

## License

Private License. Copyright (c) 2026 WalterSilva5. All rights reserved. See the [LICENSE](LICENSE) file for details.
