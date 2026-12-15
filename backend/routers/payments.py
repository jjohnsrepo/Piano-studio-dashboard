import uuid
from datetime import date

from fastapi import APIRouter, HTTPException, Query

from database import (
    MONTHS,
    explicit_lesson_dates_for_week,
    get_connection,
    studio_today,
    weeks_for_month,
)
from schemas import (
    MonthPaymentsResponse,
    PaymentDashboardResponse,
    PaymentUpdate,
    PaymentWeekResponse,
    TravelFeeResponse,
)
from routers.student_access import ensure_student_active

router = APIRouter(tags=["payments"])


def row_to_week(
    row, week_meta: dict, lesson_week: bool = True, due: bool = False,
    lesson_dates: list[date] | None = None,
) -> PaymentWeekResponse:
    week_start = date.fromisoformat(week_meta["week_start"])
    billing = {"billing_year": week_start.year, "billing_month": MONTHS[week_start.month - 1]}
    if row is None:
        return PaymentWeekResponse(
            **billing,
            id=None,
            week=week_meta["week"],
            week_start=week_meta["week_start"],
            label=week_meta["label"],
            lesson_dates=lesson_dates or [],
            paid=False,
            paid_date=None,
            amount=None,
            notes=None,
            lesson_week=lesson_week,
            due=due,
            upcoming=lesson_week and not due,
        )
    return PaymentWeekResponse(
        **billing,
        id=row["id"],
        week=row["week"],
        week_start=week_meta["week_start"],
        label=week_meta["label"],
        lesson_dates=lesson_dates or [],
        paid=bool(row["paid"]),
        paid_date=row["paid_date"],
        amount=row["amount"],
        notes=row["notes"],
        lesson_week=lesson_week,
        due=due,
        upcoming=lesson_week and not due,
    )


def row_to_travel_fee(row, default_amount=None, due: bool = False) -> TravelFeeResponse:
    if row is None:
        return TravelFeeResponse(
            id=None,
            paid=False,
            paid_date=None,
            amount=default_amount,
            notes=None,
            due=due,
        )
    amount = row["amount"] if row["amount"] is not None else default_amount
    return TravelFeeResponse(
        id=row["id"],
        paid=bool(row["paid"]),
        paid_date=row["paid_date"],
        amount=amount,
        notes=row["notes"],
        due=due,
    )


def ensure_student_exists(conn, student_id: str) -> None:
    row = conn.execute("SELECT id FROM students WHERE id = ?", (student_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Student not found")


def valid_week_for_month(year: int, month: str, week: int) -> dict:
    if month not in MONTHS:
        raise HTTPException(status_code=400, detail="Invalid month")
    week_defs = weeks_for_month(year, month)
    week_meta = next((w for w in week_defs if w["week"] == week), None)
    if week_meta is None:
        raise HTTPException(status_code=400, detail="Invalid week for month")
    return week_meta


def find_payment_row(conn, student_id: str, year: int, month: str, week_meta: dict):
    row = conn.execute(
        """SELECT * FROM payments
           WHERE student_id = ? AND week_start = ?""",
        (student_id, week_meta["week_start"]),
    ).fetchone()
    if row:
        return row
    return conn.execute(
        """SELECT * FROM payments
           WHERE student_id = ? AND year = ? AND month = ? AND week = ?""",
        (student_id, year, month, week_meta["week"]),
    ).fetchone()


@router.get(
    "/api/students/{student_id}/payments",
    response_model=PaymentDashboardResponse,
)
def list_payments(student_id: str, year: int = Query(...)):
    as_of_date = studio_today()
    with get_connection() as conn:
        ensure_student_exists(conn, student_id)
        student = conn.execute(
            """SELECT out_of_teaching_range, travel_fee_amount
               FROM students WHERE id = ?""",
            (student_id,),
        ).fetchone()
        out_of_range = bool(student["out_of_teaching_range"])
        default_travel_fee = student["travel_fee_amount"]

        rows = conn.execute(
            "SELECT * FROM payments WHERE student_id = ? AND year IN (?, ?)",
            (student_id, year - 1, year),
        ).fetchall()

        travel_rows = []
        if out_of_range:
            travel_rows = conn.execute(
                "SELECT * FROM travel_fees WHERE student_id = ? AND year = ?",
                (student_id, year),
            ).fetchall()

        by_week_start = {r["week_start"]: r for r in rows if r["week_start"]}
        by_legacy = {(r["year"], r["month"], r["week"]): r for r in rows if not r["week_start"]}
        travel_by_month = {r["month"]: r for r in travel_rows}
        result = []
        displayed_weeks = {month: [] for month in MONTHS}

        # Include December's boundary week for lessons in early January.
        # Storage and PUT keys remain based on the original Monday, not the display month.
        billing_months = [(year - 1, "December")] + [(year, month) for month in MONTHS]
        for billing_year, billing_month in billing_months:
            for week_def in weeks_for_month(billing_year, billing_month):
                row = by_week_start.get(week_def["week_start"])
                if row is None:
                    row = by_legacy.get((billing_year, billing_month, week_def["week"]))
                week_start = date.fromisoformat(week_def["week_start"])
                lesson_dates = explicit_lesson_dates_for_week(conn, student_id, week_start)
                if not lesson_dates and row is None:
                    continue
                # One tuition row per week, even if two lessons straddle a month.
                display_date = min(lesson_dates) if lesson_dates else week_start
                if display_date.year != year:
                    continue
                due = (
                    min(lesson_dates) <= as_of_date
                    if lesson_dates else bool(row["paid"])
                    or date.fromisoformat(week_def["week_end"]) < as_of_date
                )
                display_meta = {**week_def, "label": "Billing week " + week_def["label"].split(" (", 1)[1][:-1]}
                displayed_weeks[MONTHS[display_date.month - 1]].append(
                    row_to_week(row, display_meta, True, due, lesson_dates)
                )

        for month in MONTHS:
            weeks = displayed_weeks[month]
            due_weeks = [week for week in weeks if week.due]
            travel_fee = (
                row_to_travel_fee(
                    travel_by_month.get(month),
                    default_travel_fee,
                    date(year, MONTHS.index(month) + 1, 1) <= as_of_date,
                )
                if out_of_range
                else None
            )
            result.append(
                MonthPaymentsResponse(
                    month=month,
                    weeks=weeks,
                    paid_due_count=sum(1 for week in due_weeks if week.paid),
                    due_count=len(due_weeks),
                    upcoming_count=sum(1 for week in weeks if week.upcoming),
                    travel_fee=travel_fee,
                )
            )

    return PaymentDashboardResponse(as_of_date=as_of_date, months=result)


@router.put(
    "/api/students/{student_id}/payments/{year}/{month}/{week}",
    response_model=PaymentWeekResponse,
)
def upsert_payment(
    student_id: str,
    year: int,
    month: str,
    week: int,
    body: PaymentUpdate,
):
    week_meta = valid_week_for_month(year, month, week)

    with get_connection() as conn:
        ensure_student_active(conn, student_id)
        week_start = date.fromisoformat(week_meta["week_start"])
        existing = find_payment_row(conn, student_id, year, month, week_meta)
        lesson_dates = explicit_lesson_dates_for_week(conn, student_id, week_start)
        if not existing and not lesson_dates:
            raise HTTPException(
                status_code=400,
                detail="No lesson scheduled this week for this student",
            )

        paid_int = 1 if body.paid else 0

        if existing:
            conn.execute(
                """UPDATE payments
                   SET paid = ?, paid_date = ?, amount = ?, notes = ?,
                       week_start = ?, week = ?, month = ?, year = ?
                   WHERE id = ?""",
                (
                    paid_int,
                    body.paid_date.isoformat() if body.paid_date else None,
                    body.amount,
                    body.notes,
                    week_meta["week_start"],
                    week_meta["week"],
                    month,
                    year,
                    existing["id"],
                ),
            )
            payment_id = existing["id"]
        else:
            payment_id = str(uuid.uuid4())
            conn.execute(
                """INSERT INTO payments (
                       id, student_id, year, month, week, week_start,
                       paid, paid_date, amount, notes
                   ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    payment_id,
                    student_id,
                    year,
                    month,
                    week_meta["week"],
                    week_meta["week_start"],
                    paid_int,
                    body.paid_date.isoformat() if body.paid_date else None,
                    body.amount,
                    body.notes,
                ),
            )

        conn.commit()
        row = conn.execute("SELECT * FROM payments WHERE id = ?", (payment_id,)).fetchone()

    due = (
        min(lesson_dates) <= studio_today()
        if lesson_dates
        else bool(row["paid"])
        or date.fromisoformat(week_meta["week_end"]) < studio_today()
    )
    return row_to_week(row, week_meta, lesson_week=True, due=due, lesson_dates=lesson_dates)


@router.put(
    "/api/students/{student_id}/travel-fees/{year}/{month}",
    response_model=TravelFeeResponse,
)
def upsert_travel_fee(
    student_id: str,
    year: int,
    month: str,
    body: PaymentUpdate,
):
    if month not in MONTHS:
        raise HTTPException(status_code=400, detail="Invalid month")

    with get_connection() as conn:
        ensure_student_active(conn, student_id)
        student = conn.execute(
            "SELECT out_of_teaching_range, travel_fee_amount FROM students WHERE id = ?",
            (student_id,),
        ).fetchone()
        if not student or not student["out_of_teaching_range"]:
            raise HTTPException(
                status_code=400,
                detail="Student is not marked out of teaching range",
            )

        amount = body.amount if body.amount is not None else student["travel_fee_amount"]

        existing = conn.execute(
            """SELECT * FROM travel_fees
               WHERE student_id = ? AND year = ? AND month = ?""",
            (student_id, year, month),
        ).fetchone()

        paid_int = 1 if body.paid else 0

        if existing:
            fee_amount = body.amount if body.amount is not None else existing["amount"]
            if fee_amount is None:
                fee_amount = student["travel_fee_amount"]
            conn.execute(
                """UPDATE travel_fees SET paid = ?, paid_date = ?, amount = ?, notes = ?
                   WHERE id = ?""",
                (paid_int, body.paid_date.isoformat() if body.paid_date else None, fee_amount, body.notes, existing["id"]),
            )
            fee_id = existing["id"]
        else:
            fee_id = str(uuid.uuid4())
            conn.execute(
                """INSERT INTO travel_fees (
                       id, student_id, year, month, paid, paid_date, amount, notes
                   ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    fee_id,
                    student_id,
                    year,
                    month,
                    paid_int,
                    body.paid_date.isoformat() if body.paid_date else None,
                    amount,
                    body.notes,
                ),
            )

        conn.commit()
        row = conn.execute("SELECT * FROM travel_fees WHERE id = ?", (fee_id,)).fetchone()

    return row_to_travel_fee(
        row,
        student["travel_fee_amount"],
        date(year, MONTHS.index(month) + 1, 1) <= studio_today(),
    )
