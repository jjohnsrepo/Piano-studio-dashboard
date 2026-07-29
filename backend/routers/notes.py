import uuid

from fastapi import APIRouter, HTTPException

from database import get_connection
from routers.student_access import ensure_related_student_active, ensure_student_active
from schemas import NoteCreate, NoteResponse, NoteUpdate

router = APIRouter(tags=["notes"])


def row_to_note(row) -> NoteResponse:
    return NoteResponse(
        id=row["id"],
        student_id=row["student_id"],
        date=row["date"],
        note=row["note"],
    )


def ensure_student_exists(conn, student_id: str) -> None:
    row = conn.execute("SELECT id FROM students WHERE id = ?", (student_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Student not found")


@router.get("/api/students/{student_id}/notes", response_model=list[NoteResponse])
def list_notes(student_id: str):
    with get_connection() as conn:
        ensure_student_exists(conn, student_id)
        rows = conn.execute(
            "SELECT * FROM student_notes WHERE student_id = ? ORDER BY date DESC",
            (student_id,),
        ).fetchall()
    return [row_to_note(r) for r in rows]


@router.post("/api/students/{student_id}/notes", response_model=NoteResponse, status_code=201)
def create_note(student_id: str, body: NoteCreate):
    note_id = str(uuid.uuid4())
    with get_connection() as conn:
        ensure_student_active(conn, student_id)
        conn.execute(
            "INSERT INTO student_notes (id, student_id, date, note) VALUES (?, ?, ?, ?)",
            (note_id, student_id, body.date.isoformat(), body.note),
        )
        conn.commit()
        row = conn.execute("SELECT * FROM student_notes WHERE id = ?", (note_id,)).fetchone()
    return row_to_note(row)


@router.put("/api/notes/{note_id}", response_model=NoteResponse)
def update_note(note_id: str, body: NoteUpdate):
    with get_connection() as conn:
        existing = conn.execute(
            "SELECT * FROM student_notes WHERE id = ?", (note_id,)
        ).fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail="Note not found")
        ensure_related_student_active(conn, "student_notes", note_id, "Note")

        date_val = (
            body.date.isoformat() if body.date is not None else None
            if "date" in body.model_fields_set else existing["date"]
        )
        note_val = body.note if "note" in body.model_fields_set else existing["note"]

        conn.execute(
            "UPDATE student_notes SET date = ?, note = ? WHERE id = ?",
            (date_val, note_val, note_id),
        )
        conn.commit()
        row = conn.execute("SELECT * FROM student_notes WHERE id = ?", (note_id,)).fetchone()
    return row_to_note(row)


@router.delete("/api/notes/{note_id}", status_code=204)
def delete_note(note_id: str):
    with get_connection() as conn:
        ensure_related_student_active(conn, "student_notes", note_id, "Note")
        conn.execute("DELETE FROM student_notes WHERE id = ?", (note_id,))
        conn.commit()
