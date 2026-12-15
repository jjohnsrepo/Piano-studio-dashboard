import { useCallback, useEffect, useRef, useState } from 'react'
import { useParams } from 'react-router-dom'
import { paymentsApi, studentsApi } from '../api/client'
import AppLayout, { ErrorState, LoadingState } from '../components/layout/AppLayout'
import Button from '../components/ui/Button'
import Input from '../components/ui/Input'
import Textarea from '../components/ui/Textarea'
import Card from '../components/ui/Card'
import { formatDate, mondayOfWeekISO } from '../lib/constants'
import { useStudent } from '../hooks/useStudents'
import ArchivedStudentBanner from '../components/students/ArchivedStudentBanner'

function StudentBillingInfo({ student, studentId, onSaved, readOnly = false }) {
  const [editing, setEditing] = useState(false)
  const [rate, setRate] = useState('')
  const [lessonLength, setLessonLength] = useState('')
  const [lessonInterval, setLessonInterval] = useState('weekly')
  const [outOfTeachingRange, setOutOfTeachingRange] = useState(false)
  const [travelFeeAmount, setTravelFeeAmount] = useState('')
  const [saving, setSaving] = useState(false)

  function startEditing() {
    setRate(student.rate != null ? String(student.rate) : '')
    setLessonLength(student.lesson_length != null ? String(student.lesson_length) : '')
    setOutOfTeachingRange(Boolean(student.out_of_teaching_range))
    setTravelFeeAmount(
      student.travel_fee_amount != null ? String(student.travel_fee_amount) : ''
    )
    setLessonInterval(student.lesson_interval || 'weekly')
    setEditing(true)
  }

  async function handleSave(e) {
    e.preventDefault()
    setSaving(true)
    try {
      await studentsApi.update(studentId, {
        rate: rate !== '' ? parseFloat(rate) : null,
        lesson_length: lessonLength !== '' ? parseInt(lessonLength, 10) : null,
        out_of_teaching_range: outOfTeachingRange,
        travel_fee_amount:
          outOfTeachingRange && travelFeeAmount !== ''
            ? parseFloat(travelFeeAmount)
            : null,
        lesson_interval: lessonInterval,
      })
      setEditing(false)
      onSaved()
    } catch (err) {
      alert(err.message)
    } finally {
      setSaving(false)
    }
  }

  if (!student) return null

  return (
    <Card className="mb-6">
      <div className="flex items-center justify-between mb-4">
        <h2 className="font-semibold text-charcoal">Lesson Details</h2>
        {!editing && !readOnly && (
          <Button variant="ghost" size="sm" onClick={startEditing}>
            Edit
          </Button>
        )}
      </div>

      {editing ? (
        <form onSubmit={handleSave} className="flex flex-col gap-4">
          <div className="flex flex-col sm:flex-row gap-4 sm:items-end">
            <Input
              id="student-rate"
              label="Rate ($ per lesson)"
              type="number"
              min="0"
              step="0.01"
              placeholder="0.00"
              value={rate}
              onChange={(e) => setRate(e.target.value)}
              className="flex-1"
            />
            <Input
              id="student-lesson-length"
              label="Lesson Length (minutes)"
              type="number"
              min="1"
              step="1"
              placeholder="30"
              value={lessonLength}
              onChange={(e) => setLessonLength(e.target.value)}
              className="flex-1"
            />
          </div>
          <div className="flex flex-col gap-1.5">
            <label htmlFor="lesson-interval" className="text-sm font-medium text-charcoal/80">
              Typical frequency
            </label>
            <select
              id="lesson-interval"
              value={lessonInterval}
              onChange={(e) => setLessonInterval(e.target.value)}
              className="rounded-lg border border-charcoal/20 bg-white px-3 py-2 text-sm min-h-[44px] focus:outline-none focus:ring-2 focus:ring-walnut/30 focus:border-walnut"
            >
              <option value="weekly">Weekly</option>
              <option value="biweekly">Bi-weekly</option>
            </select>
          </div>
          <label className="flex items-center gap-3 min-h-[44px] cursor-pointer">
            <input
              type="checkbox"
              checked={outOfTeachingRange}
              onChange={(e) => setOutOfTeachingRange(e.target.checked)}
              className="w-5 h-5 accent-walnut cursor-pointer"
            />
            <span className="text-sm text-charcoal">Out of teaching range</span>
          </label>
          {outOfTeachingRange && (
            <Input
              id="student-travel-fee"
              label="Travel fee ($ per month)"
              type="number"
              min="0"
              step="0.01"
              placeholder="0.00"
              value={travelFeeAmount}
              onChange={(e) => setTravelFeeAmount(e.target.value)}
            />
          )}
          <div className="flex gap-2 justify-end">
            <Button type="button" variant="secondary" onClick={() => setEditing(false)} disabled={saving}>
              Cancel
            </Button>
            <Button type="submit" disabled={saving}>
              {saving ? 'Saving…' : 'Save'}
            </Button>
          </div>
        </form>
      ) : (
        <dl className="grid sm:grid-cols-2 gap-4 text-sm">
          <div>
            <dt className="text-charcoal/50 mb-1">Rate</dt>
            <dd className="font-medium text-lg text-charcoal">
              {student.rate != null ? `$${Number(student.rate).toFixed(2)}` : '—'}
              {student.rate != null && (
                <span className="text-sm font-normal text-charcoal/50"> / lesson</span>
              )}
            </dd>
          </div>
          <div>
            <dt className="text-charcoal/50 mb-1">Lesson Length</dt>
            <dd className="font-medium text-lg text-charcoal">
              {student.lesson_length != null ? `${student.lesson_length} min` : '—'}
            </dd>
          </div>
          <div>
            <dt className="text-charcoal/50 mb-1">Typical Frequency</dt>
            <dd className="font-medium text-lg text-charcoal">
              {student.lesson_interval === 'biweekly' ? 'Bi-weekly' : 'Weekly'}
            </dd>
          </div>
          <div className="sm:col-span-2">
            <dt className="text-charcoal/50 mb-1">Out of Teaching Range</dt>
            <dd className="font-medium text-charcoal">
              {student.out_of_teaching_range ? 'Yes — monthly travel fee applies' : 'No'}
            </dd>
          </div>
          {student.out_of_teaching_range && (
            <div className="sm:col-span-2">
              <dt className="text-charcoal/50 mb-1">Travel Fee</dt>
              <dd className="font-medium text-lg text-charcoal">
                {student.travel_fee_amount != null
                  ? `$${Number(student.travel_fee_amount).toFixed(2)}`
                  : '—'}
                {student.travel_fee_amount != null && (
                  <span className="text-sm font-normal text-charcoal/50"> / month</span>
                )}
              </dd>
            </div>
          )}
        </dl>
      )}
    </Card>
  )
}

function TravelFeeRow({ travelFee, month, studentId, year, onUpdate, defaultAmount, asOfDate, readOnly = false }) {
  async function togglePaid() {
    const newPaid = !travelFee.paid
    const amount = travelFee.amount ?? defaultAmount ?? null
    try {
      const updated = await paymentsApi.updateTravelFee(studentId, year, month, {
        paid: newPaid,
        paid_date: newPaid ? asOfDate : null,
        amount,
        notes: travelFee.notes,
      })
      onUpdate(updated)
    } catch (err) {
      alert(err.message)
    }
  }

  const displayAmount = travelFee.amount ?? defaultAmount

  return (
    <div
      className={`rounded-lg border p-3 transition-colors ${
        !travelFee.due
          ? 'bg-cream/70 border-charcoal/15'
          : travelFee.paid ? 'bg-paid/5 border-paid/20' : 'bg-unpaid/5 border-unpaid/20'
      }`}
    >
      <label className="flex items-center gap-3 cursor-pointer min-h-[44px]">
        <input
          type="checkbox"
          checked={travelFee.paid}
          onChange={togglePaid}
          disabled={readOnly}
          className="w-5 h-5 accent-walnut cursor-pointer"
        />
        <span className={`text-sm font-medium ${travelFee.paid ? 'text-paid' : 'text-charcoal'}`}>
          Monthly travel fee paid
          {!travelFee.due && <span className="text-charcoal/60 font-normal"> · Upcoming</span>}
          {displayAmount != null && (
            <span className="text-charcoal/60 font-normal">
              {' '}(${Number(displayAmount).toFixed(2)})
            </span>
          )}
        </span>
      </label>
    </div>
  )
}

function PaymentWeekRow({ week, month, studentId, year, onUpdate, defaultAmount, isCurrentWeek, asOfDate, readOnly = false }) {
  const [expanded, setExpanded] = useState(false)
  const [paidDate, setPaidDate] = useState(week.paid_date || '')
  const [amount, setAmount] = useState(week.amount ?? defaultAmount ?? '')
  const [notes, setNotes] = useState(week.notes || '')
  const [saving, setSaving] = useState(false)
  const rowRef = useRef(null)
  const isLessonWeek = week.lesson_week !== false
  const hasDetails = isLessonWeek || week.id
  const isEditable = !readOnly && hasDetails
  const highlightWeek = isCurrentWeek && isLessonWeek

  useEffect(() => {
    if (highlightWeek && rowRef.current) {
      rowRef.current.scrollIntoView({ behavior: 'smooth', block: 'center' })
    }
  }, [highlightWeek])

  async function togglePaid() {
    if (!isEditable) return
    const newPaid = !week.paid
    try {
      const updated = await paymentsApi.update(studentId, week.billing_year ?? year, week.billing_month ?? month, week.week, {
        paid: newPaid,
        paid_date: newPaid ? (paidDate || asOfDate) : null,
        amount: amount !== '' ? parseFloat(amount) : (defaultAmount != null ? defaultAmount : null),
        notes: notes.trim() || null,
      })
      onUpdate(updated)
      if (newPaid && !paidDate) setPaidDate(asOfDate)
    } catch (err) {
      alert(err.message)
    }
  }

  async function saveDetails() {
    if (!isEditable) return
    setSaving(true)
    try {
      const updated = await paymentsApi.update(studentId, week.billing_year ?? year, week.billing_month ?? month, week.week, {
        paid: week.paid,
        paid_date: paidDate || null,
        amount: amount !== '' ? parseFloat(amount) : null,
        notes: notes.trim() || null,
      })
      onUpdate(updated)
    } catch (err) {
      alert(err.message)
    } finally {
      setSaving(false)
    }
  }

  return (
    <div
      ref={rowRef}
      className={`rounded-lg border p-3 transition-colors ${
        !isLessonWeek
          ? 'opacity-60 bg-charcoal/5 border-charcoal/15'
          : week.upcoming
            ? 'bg-cream/70 border-charcoal/15'
          : highlightWeek
            ? 'ring-2 ring-walnut ring-offset-1'
            : week.paid
              ? 'bg-paid/5 border-paid/20'
              : 'bg-unpaid/5 border-unpaid/20'
      }`}
    >
      <div className="flex items-center gap-3">
        <label
          className={`flex items-center gap-3 flex-1 min-h-[44px] ${
            isEditable ? 'cursor-pointer' : 'cursor-not-allowed'
          }`}
        >
          <input
            type="checkbox"
            checked={week.paid}
            onChange={togglePaid}
            disabled={!isEditable}
            className="w-5 h-5 accent-walnut cursor-pointer disabled:cursor-not-allowed"
          />
          <span
            className={`text-sm font-medium flex items-center gap-2 flex-wrap ${
              !isLessonWeek ? 'text-charcoal/60' : week.paid ? 'text-paid' : 'text-charcoal'
            }`}
          >
            {week.label}
            {week.lesson_dates?.length > 0 && (
              <span className="basis-full text-xs font-normal text-charcoal/70">
                {week.lesson_dates.length === 1 ? 'Lesson: ' : 'Lessons: '}
                {week.lesson_dates.map(formatDate).join(', ')}
              </span>
            )}
            {!isLessonWeek && (
              <span className="text-xs font-medium text-charcoal/50">{week.id ? 'Recorded payment' : 'No lesson this week'}</span>
            )}
            {week.upcoming && <span className="text-xs font-medium text-charcoal/50">Upcoming</span>}
            {highlightWeek && (
              <span className="text-xs font-semibold text-walnut bg-walnut/10 rounded-full px-2 py-0.5">
                This week
              </span>
            )}
          </span>
        </label>
        {hasDetails && (
          <button
            type="button"
            onClick={() => setExpanded(!expanded)}
            className="text-walnut text-sm font-medium min-h-[44px] px-2"
            aria-expanded={expanded}
          >
            {expanded ? 'Hide' : 'Details'}
          </button>
        )}
      </div>

      {hasDetails && expanded && (
        <div className="mt-3 pt-3 border-t border-charcoal/10 flex flex-col gap-3">
          <Input
            id={`paid-date-${month}-${week.week}`}
            label="Date Paid"
            type="date"
          value={paidDate}
          onChange={(e) => setPaidDate(e.target.value)}
          disabled={readOnly}
          />
          <Input
            id={`amount-${month}-${week.week}`}
            label="Amount Paid"
            type="number"
            min="0"
            step="0.01"
            placeholder="0.00"
          value={amount}
          onChange={(e) => setAmount(e.target.value)}
          disabled={readOnly}
          />
          <Textarea
            id={`notes-${month}-${week.week}`}
            label="Payment Notes"
          value={notes}
          onChange={(e) => setNotes(e.target.value)}
          disabled={readOnly}
          />
          {!readOnly && <Button size="sm" onClick={saveDetails} disabled={saving} className="self-end">
            {saving ? 'Saving…' : 'Save Details'}
          </Button>}
        </div>
      )}
    </div>
  )
}

function PaymentMonthSection({ monthData, studentId, year, onWeekUpdate, onTravelFeeUpdate, defaultAmount, defaultTravelFeeAmount, isCurrentMonth, currentWeekStart, asOfDate, readOnly = false }) {
  const [expanded, setExpanded] = useState(isCurrentMonth)
  const hasTravelFee = monthData.travel_fee != null
  const travelDue = hasTravelFee && monthData.travel_fee.due
  const travelPaid = !travelDue || monthData.travel_fee.paid
  const hasDueItems = monthData.due_count > 0 || travelDue
  const allWeeksPaid = monthData.due_count > 0 && monthData.paid_due_count === monthData.due_count
  const allPaid = hasDueItems && (monthData.due_count === 0 || allWeeksPaid) && travelPaid
  const nonePaid = hasDueItems && monthData.paid_due_count === 0 && (!travelDue || !monthData.travel_fee.paid)

  return (
    <div className="rounded-xl border border-charcoal/10 bg-white overflow-hidden">
      <button
        type="button"
        onClick={() => setExpanded(!expanded)}
        className={`w-full flex items-center gap-4 p-4 text-left min-h-[44px] transition-colors hover:bg-cream/50 ${
          allPaid ? 'border-l-4 border-l-paid' : nonePaid ? 'border-l-4 border-l-unpaid' : 'border-l-4 border-l-charcoal/20'
        }`}
        aria-expanded={expanded}
      >
        <span className="font-medium text-charcoal flex-1 flex items-center gap-2">
          {monthData.month}
          {isCurrentMonth && (
            <span className="text-xs font-semibold text-walnut bg-walnut/10 rounded-full px-2 py-0.5">
              Current
            </span>
          )}
        </span>
        <span className="text-sm text-charcoal/50">
          {monthData.paid_due_count} / {monthData.due_count} due weeks paid
          {monthData.upcoming_count > 0 && ` · ${monthData.upcoming_count} upcoming`}
          {travelDue && (monthData.travel_fee.paid ? ' · travel paid' : ' · travel due')}
        </span>
        <span className="text-walnut text-sm font-medium">{expanded ? '−' : '+'}</span>
      </button>

      {expanded && (
        <div className="px-4 pb-4 flex flex-col gap-2 border-t border-charcoal/10 pt-3">
          {hasTravelFee && (
            <TravelFeeRow
              travelFee={monthData.travel_fee}
              month={monthData.month}
              studentId={studentId}
              year={year}
              onUpdate={(updated) => onTravelFeeUpdate(monthData.month, updated)}
              defaultAmount={defaultTravelFeeAmount}
              asOfDate={asOfDate}
              readOnly={readOnly}
            />
          )}
          {monthData.weeks.length === 0 ? (
            <p className="px-2 py-3 text-sm text-charcoal/50">
              No lesson or payment records this month.
            </p>
          ) : (
            monthData.weeks.map((week) => (
              <PaymentWeekRow
                key={`${week.week_start}-${week.id || 'new'}-${defaultAmount ?? 'none'}`}
                week={week}
                month={monthData.month}
                studentId={studentId}
                year={year}
                onUpdate={(updated) => onWeekUpdate(monthData.month, updated)}
                defaultAmount={defaultAmount}
                isCurrentWeek={week.week_start === currentWeekStart}
                asOfDate={asOfDate}
                readOnly={readOnly}
              />
            ))
          )}
        </div>
      )}
    </div>
  )
}

export default function PaymentDashboardPage() {
  const { id } = useParams()
  const { student, reload: reloadStudent } = useStudent(id)
  const [asOfDate, setAsOfDate] = useState(null)
  const currentDate = asOfDate ? new Date(`${asOfDate}T12:00:00`) : new Date()
  const currentWeekStart = mondayOfWeekISO(currentDate)
  const currentBillingYear = currentDate.getFullYear()
  const [year, setYear] = useState(currentBillingYear)
  const [months, setMonths] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)

  const load = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const data = await paymentsApi.list(id, year)
      setAsOfDate(data.as_of_date)
      setMonths(data.months)
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }, [id, year])

  useEffect(() => {
    let active = true

    ;(async () => {
      setLoading(true)
      setError(null)
      try {
        const data = await paymentsApi.list(id, year)
        if (active) {
          setAsOfDate(data.as_of_date)
          setMonths(data.months)
        }
      } catch (err) {
        if (active) setError(err.message)
      } finally {
        if (active) setLoading(false)
      }
    })()

    return () => {
      active = false
    }
  }, [id, year])

  function handleWeekUpdate(monthName, updatedWeek) {
    setMonths((prev) =>
      prev.map((month) => {
        if (month.month !== monthName) return month
        const weeks = month.weeks.map((week) =>
          week.week_start === updatedWeek.week_start ? { ...updatedWeek, label: week.label } : week
        )
        const paid_due_count = weeks.filter((week) => week.due && week.paid).length
        return { ...month, weeks, paid_due_count }
      })
    )
  }

  function handleTravelFeeUpdate(monthName, updatedTravelFee) {
    setMonths((prev) =>
      prev.map((month) =>
        month.month === monthName ? { ...month, travel_fee: updatedTravelFee } : month
      )
    )
  }

  const paidWeeks = months.reduce((sum, month) => sum + month.paid_due_count, 0)
  const totalWeeks = months.reduce((sum, month) => sum + month.due_count, 0)
  const upcomingWeeks = months.reduce((sum, month) => sum + month.upcoming_count, 0)
  const paidTravelFees = months.filter((m) => m.travel_fee?.due && m.travel_fee.paid).length
  const totalTravelFees = months.filter((m) => m.travel_fee?.due).length

  return (
    <AppLayout backTo={`/students/${id}`} backLabel="Dashboard" title="Payment Dashboard">
      <ArchivedStudentBanner student={student} className="mb-6" />
      <StudentBillingInfo
        student={student}
        studentId={id}
        onSaved={() => {
          reloadStudent()
          load()
        }}
        readOnly={student?.is_archived}
      />

      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 mb-6">
        <div>
          <p className="text-charcoal/60 text-sm">{student?.name}</p>
          <p className="text-sm text-charcoal/50 mt-1">
            {paidWeeks} of {totalWeeks} weeks paid
            {upcomingWeeks > 0 && <> · {upcomingWeeks} upcoming</>}
            {student?.out_of_teaching_range && totalTravelFees > 0 && (
              <> · {paidTravelFees} of {totalTravelFees} travel fees paid</>
            )}
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Button
            variant="secondary"
            size="sm"
            onClick={() => setYear((y) => y - 1)}
            aria-label="Previous year"
          >
            ←
          </Button>
          <span className="font-semibold min-w-[4rem] text-center">{year}</span>
          <Button
            variant="secondary"
            size="sm"
            onClick={() => setYear((y) => y + 1)}
            aria-label="Next year"
          >
            →
          </Button>
        </div>
      </div>

      {loading && <LoadingState />}
      {error && <ErrorState message={error} onRetry={load} />}

      {!loading && !error && (
        <div className="flex flex-col gap-3">
          {months.map((monthData) => (
            <PaymentMonthSection
              key={monthData.month}
              monthData={monthData}
              studentId={id}
              year={year}
              onWeekUpdate={handleWeekUpdate}
              onTravelFeeUpdate={handleTravelFeeUpdate}
              defaultAmount={student?.rate ?? null}
              defaultTravelFeeAmount={student?.travel_fee_amount ?? null}
              isCurrentMonth={
                year === currentBillingYear &&
                monthData.weeks.some((w) => w.week_start === currentWeekStart)
              }
              currentWeekStart={currentWeekStart}
              asOfDate={asOfDate || new Date().toISOString().slice(0, 10)}
              readOnly={student?.is_archived}
            />
          ))}
        </div>
      )}
    </AppLayout>
  )
}
