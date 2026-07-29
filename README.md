# Piano Studio Dashboard

A full-stack web app for piano teachers to manage students, plan lessons, track lesson history, and monitor weekly tuition payments — all from a single dashboard.

It ships as a single Docker image: a FastAPI backend that serves both the REST API and the prebuilt React frontend, backed by a local SQLite database.

> **Note:** This is a personal/portfolio project. It has **no authentication** — anyone who can reach the URL has full access. Run it on a private network (LAN, Tailscale, VPN) or put it behind a reverse proxy with auth before exposing it publicly.

## Features

| Area | What it does |
|------|--------------|
| **Student list** | Add, search, edit, and remove students. Each student stores name, age, parent/guardian, first lesson date, rate, lesson length, and whether they are out of teaching range. A badge shows whether the student has any overdue payments at a glance. |
| **Student dashboard** | Hub for a single student with quick links, an explicitly scheduled next lesson, and overdue-schedule visibility. |
| **Lesson plan** | Explicitly schedule the next lesson and optionally draft what to teach, assign as homework, and remember. One active plan per student. |
| **Lesson history** | Log past lessons with date, material taught, homework, and notes. Full CRUD on lesson records. |
| **Repertoire & books** | Track every piece and method book as in progress, completed, or dropped, with optional start and end dates. Revisited material remains a separate study period. |
| **Payment dashboard** | Track weekly tuition only for explicitly scheduled or completed lessons and existing payment records. For out-of-range students, also track a monthly travel fee. |
| **About & notes** | View and edit student profile details. Keep a dated log of free-form notes about the student. |
| **Agent tools** | An optional MCP server lets an OpenClaw agent search and update students, query schedules and lesson history, manage lesson plans and material history, and track weekly payments over local stdio or LAN HTTP. |

## Tech Stack

### Frontend
- **React 19** — UI components and page routing
- **React Router 7** — client-side navigation between pages
- **Vite 8** — dev server and production build
- **Tailwind CSS 4** — styling (via `@tailwindcss/vite`)

### Backend
- **Python 3.12** with **FastAPI** — REST API
- **Uvicorn** — ASGI server
- **Pydantic** — request/response validation
- **SQLite** — local file-based database (`backend/data/studio.db`)

### Packaging
- **Docker** — multi-stage build (Node builds the frontend, Python serves it)
- **Docker Compose** — one service plus a named volume for the database

## Quick Start (Docker Compose)

The fastest way to run the app. Requires only Docker.

```bash
# Clone the repo
git clone <your-repo-url> piano-studio-dashboard
cd piano-studio-dashboard

# Start the app
docker compose up -d
```

Open **http://localhost:8000**.

The database is stored in a named Docker volume (`piano-data`), so your data persists across restarts and image updates. The app starts with an empty database — add your students through the UI.

### Load synthetic demo data

For a disposable local/testing database, replace all local records with synthetic demo students and payment examples:

```bash
# Local development
backend/.venv/bin/python backend/seed_demo.py --reset

# Docker Compose
docker compose exec app python seed_demo.py --reset
```

The reset command is intentionally explicit and never runs during normal startup. Payment due dates use `STUDIO_TIMEZONE`, which defaults to `America/New_York`; override it in your shell or Compose environment if your studio is elsewhere.

To stop:

```bash
docker compose down          # stop, keep data
docker compose down -v       # stop and DELETE the data volume
```

### Updating

```bash
docker compose pull          # get the latest image
docker compose up -d         # recreate the container
```

### Build from source instead of the published image

`docker-compose.yml` pulls a prebuilt image by default. To build locally from the `Dockerfile`, change the service in `docker-compose.yml`:

```yaml
services:
  app:
    build: .                 # build from the local Dockerfile
    # image: johnsonj2026/piano-studio:latest   # (comment out)
    container_name: piano-studio
    ports:
      - "8000:8000"
    volumes:
      - piano-data:/app/backend/data
    restart: unless-stopped
```

Then:

```bash
docker compose up -d --build
```

### Run with plain Docker (no Compose)

```bash
docker build -t piano-studio .
docker run -d \
  --name piano-studio \
  -p 8000:8000 \
  -v piano-data:/app/backend/data \
  --restart unless-stopped \
  piano-studio
```

## How It Works (End to End)

```
Browser (React SPA)
       │
       │  fetch("/api/...")
       ▼
┌──────────────────────────────┐
│  Container :8000 (FastAPI)    │
│  ├── serves built dist/ (SPA) │
│  └── /api/* REST endpoints    │
└───────────────┬──────────────┘
                │ SQL
                ▼
        ┌──────────────────┐
        │  studio.db        │  ← Docker volume: piano-data
        │  (SQLite)         │     mounted at /app/backend/data
        └──────────────────┘
```

1. **User interaction** — The teacher opens the React app in the browser. Pages under `src/pages/` render forms, lists, and dashboards. Shared UI lives in `src/components/`.
2. **API calls** — Page components call helper functions in `src/api/client.js`, which send JSON requests to `/api/*` endpoints.
3. **Single origin** — In production (the Docker image), FastAPI serves the built React app from `dist/` and the `/api` routes on the same port, so there is no CORS or proxy to configure.
4. **API layer** — FastAPI routers in `backend/routers/` handle CRUD for students, lessons, lesson plans, payments (including travel fees), and notes. Pydantic schemas in `backend/schemas.py` validate incoming and outgoing data.
5. **Database** — Each router reads and writes to SQLite via `backend/database.py`. Tables are created automatically on startup, with migrations for existing databases. Students are archived before deletion; confirmed permanent deletion cascades through lessons, plans, payments, fees, notes, materials, and lifecycle history.
6. **Response** — JSON responses flow back through the API client to React state, and the UI re-renders with the updated data.

The active lesson plan's optional `scheduled_date` is the only source of truth for
the next lesson. First lesson date and typical frequency are profile metadata and
never generate appointments or payment obligations.

### Data model

```
students               (rate, lesson_length, out_of_teaching_range)
  ├── lessons          (past lesson records)
  ├── lesson_plans     (one active plan and explicit next date per student)
  ├── payments         (per week, per month, per year)
  ├── travel_fees      (per month, per year — only for out-of-range students)
  ├── student_notes    (dated free-form notes)
  ├── student_materials (pieces and method-book study periods)
  └── student_status_events (immutable archive/restore history)
```

## Project Structure

```
piano-studio-dashboard/
├── src/                        # React frontend
│   ├── pages/                  # Route-level pages
│   ├── components/             # Reusable UI and layout
│   ├── api/client.js           # Fetch wrappers for all API endpoints
│   ├── hooks/                  # Shared data-fetching hooks
│   └── lib/                    # Constants and helpers
├── backend/
│   ├── main.py                 # FastAPI app, CORS, static file serving
│   ├── mcp_server.py           # stdio/LAN HTTP MCP tools for OpenClaw
│   ├── studio_service.py       # Validated agent workflows and database queries
│   ├── database.py             # SQLite schema, migrations, helpers
│   ├── schemas.py              # Pydantic models
│   ├── routers/                # API route handlers
│   └── data/                   # SQLite database lives here (gitignored)
├── Dockerfile                  # Multi-stage build (frontend + backend)
├── docker-compose.yml          # App service + named data volume
├── .dockerignore
├── vite.config.js              # Vite + Tailwind + API proxy config
└── package.json
```

## Local Development (without Docker)

Useful for hacking on the code with hot reload. Requires Node.js 20+ and Python 3.12.

### Install

```bash
# Frontend dependencies (project root)
npm install

# Backend dependencies
cd backend
python3 -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

### Run (two terminals)

```bash
# Terminal 1 — API (from backend/)
source .venv/bin/activate
uvicorn main:app --reload --port 8000

# Terminal 2 — UI (from project root)
npm run dev
```

Open **http://localhost:5173**. The Vite dev server proxies `/api` to FastAPI on port 8000.

API docs: **http://127.0.0.1:8000/docs**

### Production-style single server (no Docker)

```bash
npm run build          # from project root
cd backend
uvicorn main:app --host 0.0.0.0 --port 8000
```

Open **http://127.0.0.1:8000** — FastAPI serves both the built React app and the API.

## Database & Backups

All data lives in a single SQLite file at `backend/data/studio.db`. With Docker, that path is the `piano-data` volume.

**Back up (Docker):**

```bash
docker cp piano-studio:/app/backend/data/studio.db ./studio-backup-$(date +%Y%m%d).db
```

**Restore (Docker):**

```bash
docker cp ./studio-backup.db piano-studio:/app/backend/data/studio.db
docker compose restart
```

**Back up (local, no Docker):**

```bash
cp backend/data/studio.db ~/Backups/studio-backup-$(date +%Y%m%d).db
```

The database is intentionally **not** committed to git (see `.gitignore`) so no real student data ends up in the repository.

See [`backend/README.md`](backend/README.md) for additional backend details,
including local OpenClaw MCP installation, registration, and verification.
