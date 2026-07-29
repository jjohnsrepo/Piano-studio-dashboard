import { useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { lessonPlansApi } from '../api/client'
import AppLayout, { ErrorState, LoadingState } from '../components/layout/AppLayout'
import Button from '../components/ui/Button'
import Input from '../components/ui/Input'
import Textarea from '../components/ui/Textarea'
import Card from '../components/ui/Card'
import ConfirmDialog from '../components/ui/ConfirmDialog'
import ArchivedStudentBanner from '../components/students/ArchivedStudentBanner'
import { useStudent } from '../hooks/useStudents'

export default function LessonPlanPage() {
  const { id } = useParams()
  const navigate = useNavigate()
  const { student, loading: studentLoading, error: studentError, reload: reloadStudent } = useStudent(id)
  const [scheduledDate, setScheduledDate] = useState('')
  const [taught, setTaught] = useState('')
  const [homework, setHomework] = useState('')
  const [notes, setNotes] = useState('')
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState(null)
  const [hasPlan, setHasPlan] = useState(false)
  const [showDeleteConfirm, setShowDeleteConfirm] = useState(false)
  const [deleting, setDeleting] = useState(false)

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
          setScheduledDate('')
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

  async function handleDelete() {
    setDeleting(true)
    try {
      await lessonPlansApi.delete(id)
      setShowDeleteConfirm(false)
      navigate(`/students/${id}`, { replace: true })
    } catch (err) {
      alert(err.message)
    } finally {
      setDeleting(false)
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
      <ArchivedStudentBanner student={student} className="mb-6" />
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
              label="Next Lesson Date (optional)"
              type="date"
              value={scheduledDate}
              onChange={(e) => setScheduledDate(e.target.value)}
              disabled={student.is_archived}
            />
            <Textarea
              id="plan-taught"
              label="What to Teach"
              value={taught}
              onChange={(e) => setTaught(e.target.value)}
              placeholder="Scales, new piece, technique focus…"
              disabled={student.is_archived}
            />
            <Textarea
              id="plan-homework"
              label="Homework to Assign"
              value={homework}
              onChange={(e) => setHomework(e.target.value)}
              placeholder="Practice goals for the week…"
              disabled={student.is_archived}
            />
            <Textarea
              id="plan-notes"
              label="Plan Notes"
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
              placeholder="Materials to bring, reminders, goals…"
              disabled={student.is_archived}
            />

            <div className="flex flex-wrap gap-3 justify-end pt-2">
              {hasPlan && !student.is_archived && (
                <Button
                  type="button"
                  variant="danger"
                  onClick={() => setShowDeleteConfirm(true)}
                  disabled={saving}
                >
                  Delete Plan
                </Button>
              )}
              {!student.is_archived && (
                <Button type="submit" disabled={saving}>
                  {saving ? 'Saving…' : hasPlan ? 'Update Plan' : 'Save Plan'}
                </Button>
              )}
            </div>
          </form>
        </Card>
      )}

      {hasPlan && !loading && !student.is_archived && (
        <p className="text-sm text-charcoal/50 mt-4 text-center">
          <Link to={`/students/${id}/lessons`} className="text-walnut hover:underline">
            Go to Lesson History
          </Link>
          {' '}to record this lesson when it&apos;s done.
        </p>
      )}

      {!student.is_archived && <ConfirmDialog
        open={showDeleteConfirm}
        onClose={() => setShowDeleteConfirm(false)}
        onConfirm={handleDelete}
        title="Delete Lesson Plan"
        message={`Delete the lesson plan for ${student.name}? This cannot be undone.`}
        confirmLabel="Delete Plan"
        loading={deleting}
      />}
    </AppLayout>
  )
}
