import { useCallback, useEffect, useState } from 'react'
import { useParams } from 'react-router-dom'
import { notesApi, studentsApi } from '../api/client'
import AppLayout, { EmptyState, ErrorState, LoadingState } from '../components/layout/AppLayout'
import Button from '../components/ui/Button'
import Input from '../components/ui/Input'
import Textarea from '../components/ui/Textarea'
import Modal, { ModalActions } from '../components/ui/Modal'
import ConfirmDialog from '../components/ui/ConfirmDialog'
import Card from '../components/ui/Card'
import { formatDate, todayISO } from '../lib/constants'
import { useStudent } from '../hooks/useStudents'

function NoteForm({ onClose, onSaved, studentId, initial }) {
  const [date, setDate] = useState(initial?.date || todayISO())
  const [note, setNote] = useState(initial?.note || '')
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState(null)

  async function handleSubmit(e) {
    e.preventDefault()
    if (!note.trim()) {
      setError('Note text is required')
      return
    }
    setSaving(true)
    setError(null)
    try {
      if (initial?.id) {
        await notesApi.update(initial.id, { date, note: note.trim() })
      } else {
        await notesApi.create(studentId, { date, note: note.trim() })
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
    <Modal open onClose={onClose} title={initial?.id ? 'Edit Note' : 'Add Note'}>
      <form onSubmit={handleSubmit} className="flex flex-col gap-4">
        <Input
          id="note-date"
          label="Date"
          type="date"
          value={date}
          onChange={(e) => setDate(e.target.value)}
          required
        />
        <Textarea
          id="note-text"
          label="Note"
          value={note}
          onChange={(e) => setNote(e.target.value)}
          required
        />
        {error && <p className="text-sm text-unpaid">{error}</p>}
        <ModalActions>
          <Button type="button" variant="secondary" onClick={onClose} disabled={saving}>
            Cancel
          </Button>
          <Button type="submit" disabled={saving}>
            {saving ? 'Saving…' : 'Save Note'}
          </Button>
        </ModalActions>
      </form>
    </Modal>
  )
}

export default function AboutPage() {
  const { id } = useParams()
  const { student, loading: studentLoading, error: studentError, reload: reloadStudent } = useStudent(id)
  const [notes, setNotes] = useState([])
  const [notesLoading, setNotesLoading] = useState(true)
  const [notesError, setNotesError] = useState(null)
  const [editing, setEditing] = useState(false)
  const [form, setForm] = useState(null)
  const [saving, setSaving] = useState(false)
  const [showNoteForm, setShowNoteForm] = useState(false)
  const [editNote, setEditNote] = useState(null)
  const [deleteNoteTarget, setDeleteNoteTarget] = useState(null)
  const [deleting, setDeleting] = useState(false)

  const loadNotes = useCallback(async () => {
    setNotesLoading(true)
    setNotesError(null)
    try {
      const data = await notesApi.list(id)
      setNotes(data)
    } catch (err) {
      setNotesError(err.message)
    } finally {
      setNotesLoading(false)
    }
  }, [id])

  useEffect(() => {
    let active = true

    ;(async () => {
      setNotesLoading(true)
      setNotesError(null)
      try {
        const data = await notesApi.list(id)
        if (active) setNotes(data)
      } catch (err) {
        if (active) setNotesError(err.message)
      } finally {
        if (active) setNotesLoading(false)
      }
    })()

    return () => {
      active = false
    }
  }, [id])

  function startEditing() {
    if (!student) return
    setForm({
      name: student.name || '',
      age: student.age ?? '',
      parent_name: student.parent_name || '',
      first_lesson_date: student.first_lesson_date || '',
      lesson_interval: student.lesson_interval || 'weekly',
    })
    setEditing(true)
  }

  async function handleSaveInfo(e) {
    e.preventDefault()
    setSaving(true)
    try {
      await studentsApi.update(id, {
        name: form.name.trim(),
        age: form.age !== '' ? parseInt(form.age, 10) : null,
        parent_name: form.parent_name.trim() || null,
        first_lesson_date: form.first_lesson_date || null,
        lesson_interval: form.lesson_interval,
      })
      setEditing(false)
      reloadStudent()
    } catch (err) {
      alert(err.message)
    } finally {
      setSaving(false)
    }
  }

  async function handleDeleteNote() {
    if (!deleteNoteTarget) return
    setDeleting(true)
    try {
      await notesApi.delete(deleteNoteTarget.id)
      setDeleteNoteTarget(null)
      loadNotes()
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
    <AppLayout backTo={`/students/${id}`} backLabel="Dashboard" title="About">
      <Card className="mb-6">
        <div className="flex items-center justify-between mb-4">
          <h2 className="font-semibold text-lg">Student Information</h2>
          {!editing && (
            <Button variant="ghost" size="sm" onClick={startEditing}>
              Edit
            </Button>
          )}
        </div>

        {editing && form ? (
          <form onSubmit={handleSaveInfo} className="flex flex-col gap-4">
            <Input
              id="edit-name"
              label="Student Name"
              value={form.name}
              onChange={(e) => setForm({ ...form, name: e.target.value })}
              required
            />
            <Input
              id="edit-age"
              label="Age"
              type="number"
              min="1"
              value={form.age}
              onChange={(e) => setForm({ ...form, age: e.target.value })}
            />
            <Input
              id="edit-parent"
              label="Parent/Guardian Name"
              value={form.parent_name}
              onChange={(e) => setForm({ ...form, parent_name: e.target.value })}
            />
            <Input
              id="edit-first-lesson"
              label="First Lesson Date"
              type="date"
              value={form.first_lesson_date}
              onChange={(e) => setForm({ ...form, first_lesson_date: e.target.value })}
            />
            <div className="flex flex-col gap-1.5">
              <label htmlFor="edit-lesson-interval" className="text-sm font-medium text-charcoal/80">
                Typical frequency
              </label>
              <select
                id="edit-lesson-interval"
                value={form.lesson_interval}
                onChange={(e) => setForm({ ...form, lesson_interval: e.target.value })}
                className="rounded-lg border border-charcoal/20 bg-white px-3 py-2 text-sm min-h-[44px] focus:outline-none focus:ring-2 focus:ring-walnut/30 focus:border-walnut"
              >
                <option value="weekly">Weekly</option>
                <option value="biweekly">Bi-weekly</option>
              </select>
            </div>
            <div className="flex gap-3 justify-end">
              <Button type="button" variant="secondary" onClick={() => setEditing(false)} disabled={saving}>
                Cancel
              </Button>
              <Button type="submit" disabled={saving}>
                {saving ? 'Saving…' : 'Save'}
              </Button>
            </div>
          </form>
        ) : (
          <dl className="grid gap-3 text-sm">
            <div className="flex gap-2">
              <dt className="text-charcoal/50 w-36 shrink-0">Name</dt>
              <dd className="font-medium">{student.name}</dd>
            </div>
            <div className="flex gap-2">
              <dt className="text-charcoal/50 w-36 shrink-0">Age</dt>
              <dd>{student.age ?? '—'}</dd>
            </div>
            <div className="flex gap-2">
              <dt className="text-charcoal/50 w-36 shrink-0">Parent/Guardian</dt>
              <dd>{student.parent_name || '—'}</dd>
            </div>
            <div className="flex gap-2">
              <dt className="text-charcoal/50 w-36 shrink-0">First Lesson</dt>
              <dd>{formatDate(student.first_lesson_date)}</dd>
            </div>
            <div className="flex gap-2">
              <dt className="text-charcoal/50 w-36 shrink-0">Typical Frequency</dt>
              <dd>{student.lesson_interval === 'biweekly' ? 'Bi-weekly' : 'Weekly'}</dd>
            </div>
          </dl>
        )}
      </Card>

      <div className="flex items-center justify-between mb-4">
        <h2 className="font-semibold text-lg">Notes</h2>
        <Button size="sm" onClick={() => setShowNoteForm(true)}>Add Note</Button>
      </div>

      {notesLoading && <LoadingState />}
      {notesError && <ErrorState message={notesError} onRetry={loadNotes} />}

      {!notesLoading && !notesError && notes.length === 0 && (
        <EmptyState message="No notes yet." action={<Button size="sm" onClick={() => setShowNoteForm(true)}>Add Note</Button>} />
      )}

      {!notesLoading && !notesError && notes.length > 0 && (
        <>
          <div className="hidden md:block overflow-x-auto rounded-xl border border-charcoal/10 bg-white">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-charcoal/10 bg-cream/50">
                  <th className="text-left p-3 font-medium">Date</th>
                  <th className="text-left p-3 font-medium">Note</th>
                  <th className="text-right p-3 font-medium">Actions</th>
                </tr>
              </thead>
              <tbody>
                {notes.map((n) => (
                  <tr key={n.id} className="border-b border-charcoal/5 last:border-0">
                    <td className="p-3 whitespace-nowrap">{formatDate(n.date)}</td>
                    <td className="p-3">{n.note}</td>
                    <td className="p-3 text-right whitespace-nowrap">
                      <Button variant="ghost" size="sm" onClick={() => setEditNote(n)}>Edit</Button>
                      <Button variant="ghost" size="sm" className="text-unpaid" onClick={() => setDeleteNoteTarget(n)}>Delete</Button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="md:hidden flex flex-col gap-3">
            {notes.map((n) => (
              <div key={n.id} className="bg-white rounded-xl border border-charcoal/10 p-4">
                <p className="text-sm text-charcoal/50">{formatDate(n.date)}</p>
                <p className="mt-1">{n.note}</p>
                <div className="flex gap-2 mt-3">
                  <Button variant="ghost" size="sm" onClick={() => setEditNote(n)}>Edit</Button>
                  <Button variant="ghost" size="sm" className="text-unpaid" onClick={() => setDeleteNoteTarget(n)}>Delete</Button>
                </div>
              </div>
            ))}
          </div>
        </>
      )}

      {showNoteForm && (
        <NoteForm
          key="new-note"
          onClose={() => setShowNoteForm(false)}
          onSaved={loadNotes}
          studentId={id}
        />
      )}

      {editNote && (
        <NoteForm
          key={editNote.id}
          onClose={() => setEditNote(null)}
          onSaved={loadNotes}
          studentId={id}
          initial={editNote}
        />
      )}

      <ConfirmDialog
        open={!!deleteNoteTarget}
        onClose={() => setDeleteNoteTarget(null)}
        onConfirm={handleDeleteNote}
        title="Delete Note"
        message="Are you sure you want to delete this note?"
        loading={deleting}
      />
    </AppLayout>
  )
}
