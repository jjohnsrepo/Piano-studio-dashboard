# Piano Studio Dashboard

A full-stack web app for piano teachers to manage students, plan lessons, track lesson history, and monitor weekly tuition payments — all from a single dashboard.

## Features

| Area | What it does |
|------|--------------|
| **Student list** | Add, search, edit, and remove students. Each student stores name, age, parent/guardian, first lesson date, rate, lesson length, and whether they are out of teaching range. |
| **Student dashboard** | Hub for a single student with quick links to all related sections and a preview of the next lesson plan. |
| **Lesson plan** | Draft what to teach, assign homework, and add notes for the upcoming lesson. One active plan per student. |
| **Lesson history** | Log past lessons with date, material taught, homework, and notes. Full CRUD on lesson records. |
| **Payment dashboard** | Edit lesson billing details (rate, length, out-of-range flag). Track weekly tuition by calendar week within each month — amounts default to the student's rate. For out-of-range students, also track a monthly travel fee per month. |
| **About & notes** | View and edit student profile details. Keep a dated log of free-form notes about the student. |

## Tech Stack

### Frontend
- **React 19** — UI components and page routing
- **React Router 7** — client-side navigation between pages
- **Vite 8** — dev server and production build
- **Tailwind CSS 4** — styling (via `@tailwindcss/vite`)

### Backend
- **Python 3.9+** with **FastAPI** — REST API
- **Uvicorn** — ASGI server
- **Pydantic** — request/response validation
- **SQLite** — local file-based database (`backend/data/studio.db`)

## How It Works (End to End)

```
Browser (React SPA)
       │
       │  fetch("/api/...")
       ▼
┌──────────────────┐     dev: Vite proxy      ┌──────────────────┐
│  localhost:5173  │ ───────────────────────► │  localhost:8000  │
│  (Vite dev)      │                          │  (FastAPI)       │
└──────────────────┘                          └────────┬─────────┘
       │                                                 │
       │  prod: same origin                             │  SQL
       ▼                                                 ▼
┌──────────────────┐                          ┌──────────────────┐
│  localhost:8000  │ ◄── serves built dist/   │  studio.db       │
│  (FastAPI + SPA) │                          │  (SQLite)        │
└──────────────────┘                          └──────────────────┘
```

1. **User interaction** — The teacher opens the React app in the browser. Pages under `src/pages/` render forms, lists, and dashboards. Shared UI lives in `src/components/`.

2. **API calls** — Page components call helper functions in `src/api/client.js`, which send JSON requests to `/api/*` endpoints.

3. **Routing to the backend** — In development, Vite proxies `/api` requests to FastAPI on port 8000. In production, the frontend is built with `npm run build` and FastAPI serves the static files from `dist/` alongside the API on a single port.

4. **API layer** — FastAPI routers in `backend/routers/` handle CRUD for students, lessons, lesson plans, payments (including travel fees), and notes. Pydantic schemas in `backend/schemas.py` validate incoming and outgoing data.

5. **Database** — Each router reads and writes to SQLite via `backend/database.py`. Tables are created automatically on startup, with migrations for existing databases. Student records cascade-delete their related lessons, payments, travel fees, notes, and lesson plans.

6. **Response** — JSON responses flow back through the API client to React state, and the UI re-renders with the updated data.

### Data model

```
students               (rate, lesson_length, out_of_teaching_range)
  ├── lessons          (past lesson records)
  ├── lesson_plans     (one upcoming plan per student)
  ├── payments         (per week, per month, per year)
  ├── travel_fees      (per month, per year — only for out-of-range students)
  └── student_notes    (dated free-form notes)
```

## Project Structure

```
Piano-Studio-Dashboard/
├── src/                        # React frontend
│   ├── pages/                  # Route-level pages
│   ├── components/             # Reusable UI and layout
│   ├── api/client.js           # Fetch wrappers for all API endpoints
│   ├── hooks/                  # Shared data-fetching hooks
│   └── lib/                    # Constants and helpers
├── backend/
│   ├── main.py                 # FastAPI app, CORS, static file serving
│   ├── database.py             # SQLite schema, migrations, helpers
│   ├── schemas.py              # Pydantic models
│   ├── routers/                # API route handlers
│   └── data/studio.db          # Database file (created on first run)
├── dist/                       # Production frontend build output
├── vite.config.js              # Vite + Tailwind + API proxy config
└── package.json
```

## Getting Started

### Prerequisites

- Node.js (for the frontend)
- Python 3.9+ (for the backend)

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

### Development (two terminals)

```bash
# Terminal 1 — API (from backend/)
source .venv/bin/activate
uvicorn main:app --reload --port 8000

# Terminal 2 — UI (from project root)
npm run dev
```

Open **http://localhost:5173**. The Vite dev server proxies `/api` to FastAPI on port 8000.

API docs: **http://127.0.0.1:8000/docs**

### Production (single server)

```bash
npm run build          # from project root
cd backend
uvicorn main:app --port 8000
```

Open **http://127.0.0.1:8000** — FastAPI serves both the built React app and the API.

## Run with Docker

The published image bundles the built frontend and the API into a single container.

### For users (just run it)

You only need [Docker](https://docs.docker.com/get-docker/) and the `docker-compose.yml` file — no source code required:

```bash
docker compose up -d
```

Then open **http://localhost:8000**.

This pulls the prebuilt image `johnsonj2026/piano-studio` from Docker Hub and starts it. Your data is stored in a named Docker volume (`piano-data`) and persists across restarts and upgrades.

Common commands:

```bash
docker compose logs -f     # view server logs
docker compose down        # stop and remove the container (data is kept)
docker compose pull        # fetch the latest published image
docker compose up -d       # restart with the updated image
```

### For the maintainer (publish a new version)

Build a multi-platform image (works on both Intel/AMD and Apple Silicon machines) and push it to Docker Hub:

```bash
docker login

docker buildx build \
  --platform linux/amd64,linux/arm64 \
  -t johnsonj2026/piano-studio:latest \
  --push .
```

Users then get the new version with `docker compose pull && docker compose up -d`.

## Database

Data is stored locally in `backend/data/studio.db`. To back up, stop the server and copy the file:

```bash
cp backend/data/studio.db ~/Backups/studio-backup-$(date +%Y%m%d).db
```

See [`backend/README.md`](backend/README.md) for additional backend details.
# Piano-studio-dashboard
