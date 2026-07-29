import uuid
from datetime import date

from fastapi import APIRouter, HTTPException

from database import get_connection
from routers.student_access import ensure_related_student_active, ensure_student_active
from schemas import (
    StudentMaterialCreate,
    StudentMaterialResponse,
    StudentMaterialUpdate,
)

router = APIRouter(tags=["materials"])


def row_to_material(row) -> StudentMaterialResponse:
    return StudentMaterialResponse(
        id=row["id"],
        student_id=row["student_id"],
        title=row["title"],
        item_type=row["item_type"],
        composer_author=row["composer_author"],
        started_date=row["started_date"],
        status=row["status"],
        ended_date=row["ended_date"],
        notes=row["notes"],
    )


def ensure_student_exists(conn, student_id: str) -> None:
    row = conn.execute("SELECT id FROM students WHERE id = ?", (student_id,)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Student not found")


def validate_dates(status, started_date, ended_date) -> None:
    if isinstance(started_date, str):
        started_date = date.fromisoformat(started_date)
    if isinstance(ended_date, str):
        ended_date = date.fromisoformat(ended_date)
    if status == "in_progress" and ended_date is not None:
        raise HTTPException(
            status_code=422,
            detail="In-progress material cannot have an ended date",
        )
    if started_date is not None and ended_date is not None and ended_date < started_date:
        raise HTTPException(
            status_code=422,
            detail="Ended date cannot be earlier than started date",
        )


@router.get(
    "/api/students/{student_id}/materials",
    response_model=list[StudentMaterialResponse],
)
def list_materials(student_id: str):
    with get_connection() as conn:
        ensure_student_exists(conn, student_id)
        rows = conn.execute(
            """SELECT * FROM student_materials
               WHERE student_id = ?
               ORDER BY
                   CASE status WHEN 'in_progress' THEN 0 ELSE 1 END,
                   CASE WHEN status = 'in_progress' THEN started_date END DESC,
                   CASE WHEN status != 'in_progress' THEN ended_date END DESC,
                   started_date DESC,
                   title COLLATE NOCASE""",
            (student_id,),
        ).fetchall()
    return [row_to_material(row) for row in rows]


@router.post(
    "/api/students/{student_id}/materials",
    response_model=StudentMaterialResponse,
    status_code=201,
)
def create_material(student_id: str, body: StudentMaterialCreate):
    material_id = str(uuid.uuid4())
    with get_connection() as conn:
        ensure_student_active(conn, student_id)
        conn.execute(
            """INSERT INTO student_materials (
                   id, student_id, title, item_type, composer_author,
                   started_date, status, ended_date, notes
               ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                material_id,
                student_id,
                body.title,
                body.item_type,
                body.composer_author,
                body.started_date.isoformat() if body.started_date else None,
                body.status,
                body.ended_date.isoformat() if body.ended_date else None,
                body.notes,
            ),
        )
        conn.commit()
        row = conn.execute(
            "SELECT * FROM student_materials WHERE id = ?", (material_id,)
        ).fetchone()
    return row_to_material(row)


@router.put("/api/materials/{material_id}", response_model=StudentMaterialResponse)
def update_material(material_id: str, body: StudentMaterialUpdate):
    fields = body.model_fields_set
    if not fields:
        raise HTTPException(status_code=422, detail="No material changes were provided")

    with get_connection() as conn:
        existing = conn.execute(
            "SELECT * FROM student_materials WHERE id = ?", (material_id,)
        ).fetchone()
        if existing is None:
            raise HTTPException(status_code=404, detail="Material not found")
        ensure_related_student_active(
            conn, "student_materials", material_id, "Material"
        )

        merged = {
            "status": body.status if "status" in fields else existing["status"],
            "started_date": (
                body.started_date if "started_date" in fields else existing["started_date"]
            ),
            "ended_date": body.ended_date if "ended_date" in fields else existing["ended_date"],
        }
        validate_dates(**merged)

        assignments = []
        values = []
        for field in fields:
            value = getattr(body, field)
            if field in {"started_date", "ended_date"} and value is not None:
                value = value.isoformat()
            assignments.append(f"{field} = ?")
            values.append(value)
        values.append(material_id)
        conn.execute(
            f"UPDATE student_materials SET {', '.join(assignments)} WHERE id = ?",
            values,
        )
        conn.commit()
        row = conn.execute(
            "SELECT * FROM student_materials WHERE id = ?", (material_id,)
        ).fetchone()
    return row_to_material(row)


@router.delete("/api/materials/{material_id}", status_code=204)
def delete_material(material_id: str):
    with get_connection() as conn:
        ensure_related_student_active(
            conn, "student_materials", material_id, "Material"
        )
        conn.execute("DELETE FROM student_materials WHERE id = ?", (material_id,))
        conn.commit()
