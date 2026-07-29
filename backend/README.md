# Piano Studio Dashboard — Backend

Python FastAPI API with a local SQLite database.

## Setup

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

## Run

### Development (recommended)

Use **two terminals**:

```bash
# Terminal 1 — API (from backend/)
source .venv/bin/activate
uvicorn main:app --reload --port 8000

# Terminal 2 — UI (from project root)
npm run dev
```

Open the app at **http://localhost:5173** (not port 8000).

Port 8000 is the API only. Visiting http://127.0.0.1:8000/ without a frontend build shows API info JSON.

API health check: http://127.0.0.1:8000/api/health

### Single-server mode (production-style)

Build the frontend, then run only the backend:

```bash
# From project root
npm run build

# From backend/
uvicorn main:app --port 8000
```

Open **http://127.0.0.1:8000** — the API serves the built React app and `/api` routes together.

## Database

Data is stored in `backend/data/studio.db` (created automatically on first run).
Set `PIANO_STUDIO_DB_PATH` to an absolute path to use a different database file.

### Backup

Stop the server, then copy the database file:

```bash
cp data/studio.db ~/Backups/studio-backup-$(date +%Y%m%d).db
```

### Restore

Stop the server, replace the file, then restart:

```bash
cp ~/Backups/studio-backup.db data/studio.db
```

## Development

Run the backend (port 8000) alongside the Vite frontend (`npm run dev` from project root). The frontend proxies `/api` requests to this server.

## MCP server (OpenClaw)

The backend includes a local-only MCP server that lets a trusted agent search and
update student profiles, query scheduled or completed lessons, record completed
lessons, manage active lesson plans, maintain repertoire and method-book history,
and query or correct weekly tuition payments.
The original three convenience tools remain available for compatibility.

The server supports two transports:

- Streamable HTTP for OpenClaw running on another machine on the same LAN.
- `stdio` when OpenClaw and the dashboard database are on the same machine.

In both modes, the MCP process must run on the machine that holds the SQLite
database. No REST API or Uvicorn process is required for MCP access.

### Install

Install the updated Python dependencies in the backend virtual environment:

```bash
cd backend
source .venv/bin/activate
pip install -r requirements.txt
```

### Start it for another machine on your LAN

On the machine containing the production database, start Streamable HTTP:

```bash
cd backend
source .venv/bin/activate
python mcp_server.py \
  --transport streamable-http \
  --host 0.0.0.0 \
  --port 8002 \
  --allowed-host SERVER_LAN_IP:8002
```

Replace `SERVER_LAN_IP` with this machine's stable LAN address. The explicit
allowed host keeps the MCP SDK's DNS-rebinding protection enabled while accepting
connections addressed to the LAN IP.

The MCP URL is `http://SERVER_LAN_IP:8002/mcp`. Do not forward port `8002` on
your router. Prefer a host firewall rule that permits the OpenClaw machine's IP
and rejects other sources. This initial LAN server does not implement
authentication, so every device that can reach the port can invoke its tools.

On the OpenClaw machine, save and probe the server definition:

```bash
openclaw mcp set piano-studio '{
  "url": "http://SERVER_LAN_IP:8002/mcp",
  "transport": "streamable-http",
  "toolFilter": {
    "include": [
      "record_lesson_and_plan_next",
      "list_lessons_this_week",
      "list_unpaid_students_this_week",
      "search_students",
      "get_student",
      "update_student",
      "get_lessons_for_date_range",
      "record_completed_lesson",
      "get_lesson_plan",
      "update_lesson_plan",
      "get_payment_status",
      "mark_payment",
      "list_student_materials",
      "add_student_material",
      "update_student_material",
      "archive_student",
      "restore_student",
      "get_student_status_history"
    ]
  }
}'

openclaw mcp doctor piano-studio --probe
openclaw mcp probe piano-studio --json
```

Replace `SERVER_LAN_IP` with the database server's stable LAN address. If the
probe fails, verify that the server process is still running and that the server
firewall allows TCP port `8002` from the OpenClaw machine.

### Same-machine stdio alternative

Run these commands from the project root. Absolute paths are intentional: the
OpenClaw process may have a different working directory from your shell.

```bash
openclaw mcp add piano-studio \
  --command "$PWD/backend/.venv/bin/python" \
  --arg "$PWD/backend/mcp_server.py" \
  --cwd "$PWD/backend" \
  --env "STUDIO_TIMEZONE=America/New_York" \
  --env "PIANO_STUDIO_DB_PATH=$PWD/backend/data/studio.db" \
  --include "search_students,get_student,update_student,get_lessons_for_date_range,record_completed_lesson,get_lesson_plan,update_lesson_plan,get_payment_status,mark_payment,list_student_materials,add_student_material,update_student_material,archive_student,restore_student,get_student_status_history,record_lesson_and_plan_next,list_lessons_this_week,list_unpaid_students_this_week"
```

Check the saved definition and make a live stdio connection:

```bash
openclaw mcp status --verbose
openclaw mcp doctor piano-studio --probe
openclaw mcp probe piano-studio --json
```

If the tools do not appear in an agent session, confirm that the agent is using
OpenClaw's `coding` or `messaging` tool profile. The `minimal` profile hides MCP
tools. Also confirm that `bundle-mcp` has not been denied in the OpenClaw tool
configuration, then run `openclaw mcp reload` or restart the owning OpenClaw
process.

The OS user running OpenClaw must have read/write permission for
`backend/data/studio.db` and its containing `data` directory.

### Tool behavior

The fifteen composable tools are:

- `search_students`, `get_student`, and `update_student` for student profiles;
- `get_lessons_for_date_range` and `record_completed_lesson` for schedules and
  lesson history;
- `get_lesson_plan` and `update_lesson_plan` for the active plan; and
- `get_payment_status` and `mark_payment` for weekly tuition; and
- `list_student_materials`, `add_student_material`, and
  `update_student_material` for repertoire and method-book history; and
- `archive_student`, `restore_student`, and `get_student_status_history` for the
  student lifecycle.

OpenClaw should call `search_students` first, then use the returned stable student
ID for profile, lesson, plan, and payment operations. It must not guess an ID or
silently choose between multiple students. Dates are `YYYY-MM-DD`; conversational
dates such as "next Thursday" must be resolved before a tool call. Date ranges are
inclusive and limited to 366 days. Payment weeks run Monday through Sunday.

`lesson_plans.scheduled_date` is the only source of truth for a future lesson.
First lesson date and typical weekly/biweekly frequency are informational only;
neither the server nor an agent may infer a date from them. A plan without a date
is allowed and means “No lesson scheduled.” A past plan date remains visible as
overdue until it is completed, changed, or cleared.

`record_lesson_and_plan_next` is the original all-in-one convenience tool. It
accepts an exact full name or unique first name, records a completed lesson, and
replaces the next lesson plan atomically. It refuses ambiguous matches.

Both completed-lesson write tools are retry-safe for an identical lesson on the
same date. If a different lesson already exists for that student and date, they
return a conflict. Recording the explicitly scheduled lesson consumes its matching
plan automatically and fills omitted completion details from that plan. Recording
a lesson on another date preserves the active plan; `clear_lesson_plan=true` can
still force-clear it.

Weekly schedule and payment tools use explicit evidence only: an active scheduled
plan, a completed lesson, or an existing payment row. Recurrence metadata never
creates schedule entries or unpaid weeks.

Student searches return active students by default. Archiving preserves every
student record and the active plan, but makes the student read-only and suspends
them from active schedules and payment calculations. Search with
`status_filter="archived"` before restoring or reviewing lifecycle history.
Permanent deletion is intentionally unavailable through MCP.

Material records use `in_progress`, `completed`, or `dropped`. Completed means
passed off or successfully finished; dropped means work stopped without completion.
Dates may be unknown and must never be invented. When a student revisits the same
piece or book, add a new material record instead of overwriting the earlier study
period. Lesson text does not change material records automatically.

Example requests:

- "Find Sarah Johnson and show me her profile and current lesson plan."
- "I finished Sarah's scheduled lesson. We covered D-major scales, and I assigned
  sonatina pages 4-6. Consume that plan."
- "Update Sarah's next plan: July 27, introduce arpeggios, and practice hands
  separately."
- "Which students do I teach between July 27 and July 31?"
- "Who has not paid this week? Mark Sarah paid today."
- "Show Sarah's current pieces and method books."
- "Sarah passed off Minuet in G today. Mark that exact material completed."
- "Sarah is returning to Minuet in G; create a new study period starting today."
- "Archive Sarah because she is taking the fall semester off."
- "Find archived Sarah, show her status history, and restore her to active lessons."

For LAN-only operation, do not publish either the REST API or MCP server through
a public tunnel or router port-forward.
