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
