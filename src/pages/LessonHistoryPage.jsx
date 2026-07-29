import { useCallback, useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { lessonsApi, lessonPlansApi } from '../api/client'
import Button from '../components/ui/Button'
import Input from '../components/ui/Input'
import Textarea from '../components/ui/Textarea'
import Modal, { ModalActions } from '../components/ui/Modal'
import ConfirmDialog from '../components/ui/ConfirmDialog'
import Card from '../components/ui/Card'
import AppLayout, { EmptyState, ErrorState, LoadingState } from '../components/layout/AppLayout'
import { formatDate, todayISO } from '../lib/constants'
import { useStudent } from '../hooks/useStudents'
import ArchivedStudentBanner from '../components/students/ArchivedStudentBanner'

function LessonForm({ onClose, onSaved, studentId, initial, planPrefill }) {
  const fromPlan = !initial?.id && planPrefill
  const [date, setDate] = useState(
    initial?.date || planPrefill?.scheduled_date || todayISO()
  )
  const [taught, setTaught] = useState(initial?.taught || planPrefill?.taught || '')
  const [homework, setHomework] = useState(initial?.homework || planPrefill?.homework || '')
  const [notes, setNotes] = useState(initial?.notes || planPrefill?.notes || '')
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState(null)

  async function handleSubmit(e) {
    e.preventDefault()
    setSaving(true)
    setError(null)
    const data = {
      date,
      taught: taught.trim() || null,
      homework: homework.trim() || null,
      notes: notes.trim() || null,
    }
    try {
      if (initial?.id) {
        await lessonsApi.update(initial.id, data)
      } else {
        await lessonsApi.create(studentId, data)
      }
      onSaved()
      onClose()
    } catch (err) {
      setError(err.message)
    } finally {
      setSaving(false)
    }
  }

  return (
    <Modal open onClose={onClose} title={initial?.id ? 'Edit Lesson' : 'Add Lesson'}>
      {fromPlan && (
        <p className="text-sm text-walnut mb-4 -mt-2">
          Pre-filled from your lesson plan. Edit as needed before saving.
        </p>
      )}
      <form onSubmit={handleSubmit} className="flex flex-col gap-4">
        <Input
          id="lesson-date"
          label="Lesson Date"
          type="date"
          value={date}
          onChange={(e) => setDate(e.target.value)}
          required
        />
        <Textarea
          id="taught"
          label="What Was Taught"
          value={taught}
          onChange={(e) => setTaught(e.target.value)}
        />
        <Textarea
          id="homework"
          label="Homework Assigned"
          value={homework}
          onChange={(e) => setHomework(e.target.value)}
        />
        <Textarea
          id="notes"
          label="Additional Notes"
          value={notes}
          onChange={(e) => setNotes(e.target.value)}
        />
        {error && <p className="text-sm text-unpaid">{error}</p>}
        <ModalActions>
          <Button type="button" variant="secondary" onClick={onClose} disabled={saving}>
            Cancel
          </Button>
          <Button type="submit" disabled={saving}>
            {saving ? 'Saving…' : 'Save Lesson'}
          </Button>
        </ModalActions>
      </form>
    </Modal>
  )
}

export default function LessonHistoryPage() {
  const { id } = useParams()
  const { student } = useStudent(id)
  const [lessons, setLessons] = useState([])
  const [plan, setPlan] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)
  const [showForm, setShowForm] = useState(false)
  const [editLesson, setEditLesson] = useState(null)
  const [deleteTarget, setDeleteTarget] = useState(null)
  const [deleting, setDeleting] = useState(false)

  const load = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const [lessonsData, planData] = await Promise.all([
        lessonsApi.list(id),
        lessonPlansApi.get(id),
      ])
      setLessons(lessonsData)
      setPlan(planData)
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }, [id])

  useEffect(() => {
    let active = true

    ;(async () => {
      setLoading(true)
      setError(null)
      try {
        const [lessonsData, planData] = await Promise.all([
          lessonsApi.list(id),
          lessonPlansApi.get(id),
        ])
        if (active) {
          setLessons(lessonsData)
          setPlan(planData)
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

  async function handleDelete() {
    if (!deleteTarget) return
    setDeleting(true)
    try {
      await lessonsApi.delete(deleteTarget.id)
      setDeleteTarget(null)
      load()
    } catch (err) {
      alert(err.message)
    } finally {
      setDeleting(false)
    }
  }

  return (
    <AppLayout backTo={`/students/${id}`} backLabel="Dashboard" title="Lesson History">
      <ArchivedStudentBanner student={student} className="mb-6" />
      <div className="flex justify-between items-center mb-6">
        <p className="text-charcoal/60 text-sm">{student?.name}</p>
        {student && !student.is_archived && <div className="flex gap-2">
          <Link to={`/students/${id}/plan`}>
            <Button variant="secondary">Plan Next Lesson</Button>
          </Link>
          <Button onClick={() => setShowForm(true)}>Add Lesson</Button>
        </div>}
      </div>

      {plan && !loading && (
        <Link to={`/students/${id}/plan`} className="block mb-6 no-underline text-inherit">
          <Card hoverable className="border-walnut/30 bg-walnut/5">
            <p className="text-xs font-medium text-walnut uppercase tracking-wide mb-1">
              Upcoming lesson plan
            </p>
            {plan.scheduled_date && (
              <p className="text-sm text-charcoal/70">
                {formatDate(plan.scheduled_date)}
                {plan.taught && ` — ${plan.taught}`}
              </p>
            )}
            {!plan.scheduled_date && plan.taught && (
              <p className="text-sm text-charcoal">{plan.taught}</p>
            )}
          </Card>
        </Link>
      )}

      {loading && <LoadingState />}
      {error && <ErrorState message={error} onRetry={load} />}

      {!loading && !error && lessons.length === 0 && (
        <EmptyState
          message="No lessons recorded yet."
          action={student && !student.is_archived &&
            <div className="flex gap-2 justify-center">
              <Link to={`/students/${id}/plan`}>
                <Button variant="secondary">Plan Next Lesson</Button>
              </Link>
              <Button onClick={() => setShowForm(true)}>Add Lesson</Button>
            </div>
          }
        />
      )}

      {!loading && !error && lessons.length > 0 && (
        <>
          <div className="hidden md:block overflow-x-auto rounded-xl border border-charcoal/10 bg-white">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-charcoal/10 bg-cream/50">
                  <th className="text-left p-3 font-medium">Date</th>
                  <th className="text-left p-3 font-medium">What Was Taught</th>
                  <th className="text-left p-3 font-medium">Homework</th>
                  <th className="text-left p-3 font-medium">Notes</th>
                  {student && !student.is_archived && <th className="text-right p-3 font-medium">Actions</th>}
                </tr>
              </thead>
              <tbody>
                {lessons.map((lesson) => (
                  <tr key={lesson.id} className="border-b border-charcoal/5 last:border-0">
                    <td className="p-3 whitespace-nowrap">{formatDate(lesson.date)}</td>
                    <td className="p-3">{lesson.taught || '—'}</td>
                    <td className="p-3">{lesson.homework || '—'}</td>
                    <td className="p-3">{lesson.notes || '—'}</td>
                    {student && !student.is_archived && <td className="p-3 text-right whitespace-nowrap">
                      <Button variant="ghost" size="sm" onClick={() => setEditLesson(lesson)}>
                        Edit
                      </Button>
                      <Button variant="ghost" size="sm" className="text-unpaid" onClick={() => setDeleteTarget(lesson)}>
                        Delete
                      </Button>
                    </td>}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="md:hidden flex flex-col gap-3">
            {lessons.map((lesson) => (
              <div key={lesson.id} className="bg-white rounded-xl border border-charcoal/10 p-4">
                <p className="font-medium">{formatDate(lesson.date)}</p>
                {lesson.taught && (
                  <p className="text-sm mt-2"><span className="text-charcoal/50">Taught:</span> {lesson.taught}</p>
                )}
                {lesson.homework && (
                  <p className="text-sm mt-1"><span className="text-charcoal/50">Homework:</span> {lesson.homework}</p>
                )}
                {lesson.notes && (
                  <p className="text-sm mt-1"><span className="text-charcoal/50">Notes:</span> {lesson.notes}</p>
                )}
                {student && !student.is_archived && <div className="flex gap-2 mt-3">
                  <Button variant="ghost" size="sm" onClick={() => setEditLesson(lesson)}>Edit</Button>
                  <Button variant="ghost" size="sm" className="text-unpaid" onClick={() => setDeleteTarget(lesson)}>Delete</Button>
                </div>}
              </div>
            ))}
          </div>
        </>
      )}

      {showForm && student && !student.is_archived && (
        <LessonForm
          key="new-lesson"
          onClose={() => setShowForm(false)}
          onSaved={load}
          studentId={id}
          planPrefill={plan}
        />
      )}

      {editLesson && student && !student.is_archived && (
        <LessonForm
          key={editLesson.id}
          onClose={() => setEditLesson(null)}
          onSaved={load}
          studentId={id}
          initial={editLesson}
        />
      )}

      {student && !student.is_archived && <ConfirmDialog
        open={!!deleteTarget}
        onClose={() => setDeleteTarget(null)}
        onConfirm={handleDelete}
        title="Delete Lesson"
        message={`Delete the lesson from ${formatDate(deleteTarget?.date)}?`}
        loading={deleting}
      />}
    </AppLayout>
  )
}
