import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { lessonPlansApi } from '../api/client'
import AppLayout, { ErrorState, LoadingState } from '../components/layout/AppLayout'
import Button from '../components/ui/Button'
import Input from '../components/ui/Input'
import Textarea from '../components/ui/Textarea'
import Card from '../components/ui/Card'
import ConfirmDialog from '../components/ui/ConfirmDialog'
import { todayISO } from '../lib/constants'
import { useStudent } from '../hooks/useStudents'

function addDays(isoDate, days) {
  const [y, m, d] = isoDate.split('-').map(Number)
  const date = new Date(y, m - 1, d)
  date.setDate(date.getDate() + days)
  return date.toISOString().slice(0, 10)
}

export default function LessonPlanPage() {
  const { id } = useParams()
  const { student, loading: studentLoading, error: studentError, reload: reloadStudent } = useStudent(id)
  const [scheduledDate, setScheduledDate] = useState('')
  const [taught, setTaught] = useState('')
  const [homework, setHomework] = useState('')
  const [notes, setNotes] = useState('')
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState(null)
  const [hasPlan, setHasPlan] = useState(false)
  const [showClearConfirm, setShowClearConfirm] = useState(false)
  const [clearing, setClearing] = useState(false)

  useEffect(() => {
    let active = true

    ;(async () => {
      setLoading(true)
      setError(null)
      try {
        const plan = await lessonPlansApi.get(id)
        if (!active) return
        if (plan) {
          setScheduledDate(plan.scheduled_date || '')
          setTaught(plan.taught || '')
          setHomework(plan.homework || '')
          setNotes(plan.notes || '')
          setHasPlan(true)
        } else {
          setScheduledDate(addDays(todayISO(), 7))
          setHasPlan(false)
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
  }, [id])

  async function handleSave(e) {
    e.preventDefault()
    setSaving(true)
    setError(null)
    try {
      await lessonPlansApi.save(id, {
        scheduled_date: scheduledDate || null,
        taught: taught.trim() || null,
        homework: homework.trim() || null,
        notes: notes.trim() || null,
      })
      setHasPlan(true)
    } catch (err) {
      setError(err.message)
    } finally {
      setSaving(false)
    }
  }

  async function handleClear() {
    setClearing(true)
    try {
      await lessonPlansApi.delete(id)
      setHasPlan(false)
      setTaught('')
      setHomework('')
      setNotes('')
      setScheduledDate(addDays(todayISO(), 7))
      setShowClearConfirm(false)
    } catch (err) {
      alert(err.message)
    } finally {
      setClearing(false)
    }
  }

  if (studentLoading) {
    return (
      <AppLayout backTo={`/students/${id}`} backLabel="Dashboard">
        <LoadingState />
      </AppLayout>
    )
  }

  if (studentError || !student) {
    return (
      <AppLayout backTo={`/students/${id}`} backLabel="Dashboard">
        <ErrorState message={studentError || 'Student not found'} onRetry={reloadStudent} />
      </AppLayout>
    )
  }

  return (
    <AppLayout backTo={`/students/${id}`} backLabel="Dashboard" title="Plan Next Lesson">
      <p className="text-charcoal/60 text-sm mb-6">
        Plan what to cover in {student.name}&apos;s upcoming lesson. When you record the lesson,
        these fields pre-fill automatically.
      </p>

      {loading && <LoadingState />}
      {error && !loading && <ErrorState message={error} />}

      {!loading && !error && (
        <Card>
          <form onSubmit={handleSave} className="flex flex-col gap-4">
            <Input
              id="plan-date"
              label="Scheduled Date"
              type="date"
              value={scheduledDate}
              onChange={(e) => setScheduledDate(e.target.value)}
            />
            <Textarea
              id="plan-taught"
              label="What to Teach"
              value={taught}
              onChange={(e) => setTaught(e.target.value)}
              placeholder="Scales, new piece, technique focus…"
            />
            <Textarea
              id="plan-homework"
              label="Homework to Assign"
              value={homework}
              onChange={(e) => setHomework(e.target.value)}
              placeholder="Practice goals for the week…"
            />
            <Textarea
              id="plan-notes"
              label="Plan Notes"
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
              placeholder="Materials to bring, reminders, goals…"
            />

            <div className="flex flex-wrap gap-3 justify-end pt-2">
              {hasPlan && (
                <Button
                  type="button"
                  variant="secondary"
                  onClick={() => setShowClearConfirm(true)}
                  disabled={saving}
                >
                  Clear Plan
                </Button>
              )}
              <Button type="submit" disabled={saving}>
                {saving ? 'Saving…' : hasPlan ? 'Update Plan' : 'Save Plan'}
              </Button>
            </div>
          </form>
        </Card>
      )}

      {hasPlan && !loading && (
        <p className="text-sm text-charcoal/50 mt-4 text-center">
          <Link to={`/students/${id}/lessons`} className="text-walnut hover:underline">
            Go to Lesson History
          </Link>
          {' '}to record this lesson when it&apos;s done.
        </p>
      )}

      <ConfirmDialog
        open={showClearConfirm}
        onClose={() => setShowClearConfirm(false)}
        onConfirm={handleClear}
        title="Clear Lesson Plan"
        message={`Remove the lesson plan for ${student.name}?`}
        confirmLabel="Clear"
        loading={clearing}
      />
    </AppLayout>
  )
}
