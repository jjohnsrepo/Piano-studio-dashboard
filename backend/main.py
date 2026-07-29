from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from database import init_db
from routers import lessons, lesson_plans, materials, notes, payments, students

DIST_DIR = Path(__file__).parent.parent / "dist"


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


app = FastAPI(title="Piano Studio Dashboard API", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(students.router)
app.include_router(lessons.router)
app.include_router(lesson_plans.router)
app.include_router(payments.router)
app.include_router(notes.router)
app.include_router(materials.router)


@app.get("/api/health")
def health():
    return {"status": "ok"}


def _frontend_built() -> bool:
    return (DIST_DIR / "index.html").exists()


@app.get("/")
def root():
    if _frontend_built():
        return FileResponse(DIST_DIR / "index.html")
    return {
        "message": "Piano Studio API is running.",
        "app": "During development, run `npm run dev` in the project root and open http://localhost:5173",
        "api_docs": "/docs",
        "health": "/api/health",
    }


@app.get("/favicon.ico", include_in_schema=False)
def favicon():
    for name in ("favicon.ico", "favicon.svg"):
        path = DIST_DIR / name
        if path.exists():
            return FileResponse(path)
    raise HTTPException(status_code=404)


if (DIST_DIR / "assets").is_dir():
    app.mount("/assets", StaticFiles(directory=DIST_DIR / "assets"), name="assets")


if _frontend_built():

    @app.get("/{path:path}", include_in_schema=False)
    def spa_fallback(path: str):
        if path.startswith("api"):
            raise HTTPException(status_code=404)
        file_path = DIST_DIR / path
        if file_path.is_file():
            return FileResponse(file_path)
        return FileResponse(DIST_DIR / "index.html")
