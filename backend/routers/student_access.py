from fastapi import HTTPException


RELATED_TABLES = {
    "lessons",
    "student_notes",
    "student_materials",
}


def get_student_or_404(conn, student_id: str):
    row = conn.execute("SELECT * FROM students WHERE id = ?", (student_id,)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Student not found")
    return row


def ensure_student_active(conn, student_id: str):
    row = get_student_or_404(conn, student_id)
    if row["archived_at"] is not None:
        raise HTTPException(
            status_code=409,
            detail="Student is archived; restore the student before making changes",
        )
    return row


def ensure_related_student_active(conn, table: str, record_id: str, label: str):
    if table not in RELATED_TABLES:
        raise ValueError(f"Unsupported related table: {table}")
    row = conn.execute(
        f"""SELECT students.archived_at
            FROM {table}
            JOIN students ON students.id = {table}.student_id
            WHERE {table}.id = ?""",
        (record_id,),
    ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail=f"{label} not found")
    if row["archived_at"] is not None:
        raise HTTPException(
            status_code=409,
            detail="Student is archived; restore the student before making changes",
        )
