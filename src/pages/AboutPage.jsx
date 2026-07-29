import { useCallback, useEffect, useState } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import { notesApi, studentsApi } from '../api/client'
import AppLayout, { EmptyState, ErrorState, LoadingState } from '../components/layout/AppLayout'
import ArchivedStudentBanner from '../components/students/ArchivedStudentBanner'
import Button from '../components/ui/Button'
import Card from '../components/ui/Card'
import ConfirmDialog from '../components/ui/ConfirmDialog'
import Input from '../components/ui/Input'
import Modal, { ModalActions } from '../components/ui/Modal'
import Textarea from '../components/ui/Textarea'
import { formatDate, todayISO } from '../lib/constants'
import { useStudent } from '../hooks/useStudents'

function NoteForm({ onClose, onSaved, studentId, initial }) {
  const [date, setDate] = useState(initial?.date || todayISO())
  const [note, setNote] = useState(initial?.note || '')
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState(null)

  async function handleSubmit(event) {
    event.preventDefault()
    if (!note.trim()) return setError('Note text is required')
    setSaving(true)
    setError(null)
    try {
      if (initial?.id) await notesApi.update(initial.id, { date, note: note.trim() })
      else await notesApi.create(studentId, { date, note: note.trim() })
      await onSaved()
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
        <Input id="note-date" label="Date" type="date" value={date} onChange={(event) => setDate(event.target.value)} required />
        <Textarea id="note-text" label="Note" value={note} onChange={(event) => setNote(event.target.value)} required />
        {error && <p className="text-sm text-unpaid">{error}</p>}
        <ModalActions>
          <Button variant="secondary" onClick={onClose} disabled={saving}>Cancel</Button>
          <Button type="submit" disabled={saving}>{saving ? 'Saving…' : 'Save Note'}</Button>
        </ModalActions>
      </form>
    </Modal>
  )
}

function ArchiveDialog({ student, onClose, onArchived }) {
  const [reason, setReason] = useState('')
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState(null)

  async function handleSubmit(event) {
    event.preventDefault()
    setSaving(true)
    setError(null)
    try {
      await studentsApi.archive(student.id, reason)
      onArchived()
    } catch (err) {
      setError(err.message)
      setSaving(false)
    }
  }

  return (
    <Modal open onClose={onClose} title={`Archive ${student.name}?`}>
      <form onSubmit={handleSubmit}>
        <p className="text-sm text-charcoal/70 mb-4">
          All records will be preserved. The student will leave active schedules and payments
          and remain read-only until restored.
        </p>
        <Textarea id="archive-reason" label="Reason (optional)" value={reason} onChange={(event) => setReason(event.target.value)} maxLength={500} />
        {error && <p className="text-sm text-unpaid mt-3">{error}</p>}
        <ModalActions>
          <Button variant="secondary" onClick={onClose} disabled={saving}>Cancel</Button>
          <Button type="submit" disabled={saving}>{saving ? 'Archiving…' : 'Archive Student'}</Button>
        </ModalActions>
      </form>
    </Modal>
  )
}

function formatEventTime(value) {
  if (!value) return '—'
  const parsed = new Date(value)
  if (Number.isNaN(parsed.getTime())) return value
  return parsed.toLocaleString('en-US', {
    month: 'short', day: 'numeric', year: 'numeric', hour: 'numeric', minute: '2-digit',
  })
}

export default function AboutPage() {
  const { id } = useParams()
  const navigate = useNavigate()
  const { student, loading: studentLoading, error: studentError, reload: reloadStudent } = useStudent(id)
  const [notes, setNotes] = useState([])
  const [history, setHistory] = useState([])
  const [recordsLoading, setRecordsLoading] = useState(true)
  const [recordsError, setRecordsError] = useState(null)
  const [editing, setEditing] = useState(false)
  const [form, setForm] = useState(null)
  const [saving, setSaving] = useState(false)
  const [showNoteForm, setShowNoteForm] = useState(false)
  const [editNote, setEditNote] = useState(null)
  const [deleteNoteTarget, setDeleteNoteTarget] = useState(null)
  const [deleting, setDeleting] = useState(false)
  const [showArchive, setShowArchive] = useState(false)

  const loadRecords = useCallback(async () => {
    setRecordsLoading(true)
    setRecordsError(null)
    try {
      const [notesData, historyData] = await Promise.all([
        notesApi.list(id),
        studentsApi.statusHistory(id),
      ])
      setNotes(notesData)
      setHistory(historyData)
    } catch (err) {
      setRecordsError(err.message)
    } finally {
      setRecordsLoading(false)
    }
  }, [id])

  useEffect(() => {
    let active = true
    Promise.all([notesApi.list(id), studentsApi.statusHistory(id)])
      .then(([notesData, historyData]) => {
        if (!active) return
        setNotes(notesData)
        setHistory(historyData)
      })
      .catch((err) => {
        if (active) setRecordsError(err.message)
      })
      .finally(() => {
        if (active) setRecordsLoading(false)
      })
    return () => { active = false }
  }, [id])

  function startEditing() {
    setForm({
      name: student.name || '', age: student.age ?? '', parent_name: student.parent_name || '',
      first_lesson_date: student.first_lesson_date || '', lesson_interval: student.lesson_interval || 'weekly',
    })
    setEditing(true)
  }

  async function handleSaveInfo(event) {
    event.preventDefault()
    setSaving(true)
    try {
      await studentsApi.update(id, {
        name: form.name.trim(), age: form.age !== '' ? parseInt(form.age, 10) : null,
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
      await loadRecords()
    } catch (err) {
      alert(err.message)
    } finally {
      setDeleting(false)
    }
  }

  if (studentLoading) return <AppLayout backTo={`/students/${id}`} backLabel="Dashboard"><LoadingState /></AppLayout>
  if (studentError || !student) return <AppLayout backTo="/" backLabel="Students"><ErrorState message={studentError || 'Student not found'} onRetry={reloadStudent} /></AppLayout>

  const readOnly = student.is_archived

  return (
    <AppLayout backTo={`/students/${id}`} backLabel="Dashboard" title="About">
      <ArchivedStudentBanner student={student} className="mb-6" />

      <Card className="mb-6">
        <div className="flex items-center justify-between mb-4">
          <h2 className="font-semibold text-lg">Student Information</h2>
          {!readOnly && !editing && <Button variant="ghost" size="sm" onClick={startEditing}>Edit</Button>}
        </div>
        {editing && form ? (
          <form onSubmit={handleSaveInfo} className="flex flex-col gap-4">
            <Input id="edit-name" label="Student Name" value={form.name} onChange={(event) => setForm({ ...form, name: event.target.value })} required />
            <Input id="edit-age" label="Age" type="number" min="1" value={form.age} onChange={(event) => setForm({ ...form, age: event.target.value })} />
            <Input id="edit-parent" label="Parent/Guardian Name" value={form.parent_name} onChange={(event) => setForm({ ...form, parent_name: event.target.value })} />
            <Input id="edit-first-lesson" label="First Lesson Date" type="date" value={form.first_lesson_date} onChange={(event) => setForm({ ...form, first_lesson_date: event.target.value })} />
            <label className="flex flex-col gap-1.5 text-sm font-medium text-charcoal/80">
              Typical frequency
              <select value={form.lesson_interval} onChange={(event) => setForm({ ...form, lesson_interval: event.target.value })} className="rounded-lg border border-charcoal/20 bg-white px-3 py-2 min-h-[44px]">
                <option value="weekly">Weekly</option><option value="biweekly">Bi-weekly</option>
              </select>
            </label>
            <div className="flex gap-3 justify-end"><Button variant="secondary" onClick={() => setEditing(false)} disabled={saving}>Cancel</Button><Button type="submit" disabled={saving}>{saving ? 'Saving…' : 'Save'}</Button></div>
          </form>
        ) : (
          <dl className="grid gap-3 text-sm">
            <div className="flex gap-2"><dt className="text-charcoal/50 w-36 shrink-0">Name</dt><dd className="font-medium">{student.name}</dd></div>
            <div className="flex gap-2"><dt className="text-charcoal/50 w-36 shrink-0">Age</dt><dd>{student.age ?? '—'}</dd></div>
            <div className="flex gap-2"><dt className="text-charcoal/50 w-36 shrink-0">Parent/Guardian</dt><dd>{student.parent_name || '—'}</dd></div>
            <div className="flex gap-2"><dt className="text-charcoal/50 w-36 shrink-0">First Lesson</dt><dd>{formatDate(student.first_lesson_date)}</dd></div>
            <div className="flex gap-2"><dt className="text-charcoal/50 w-36 shrink-0">Typical Frequency</dt><dd>{student.lesson_interval === 'biweekly' ? 'Bi-weekly' : 'Weekly'}</dd></div>
          </dl>
        )}
      </Card>

      <div className="flex items-center justify-between mb-4"><h2 className="font-semibold text-lg">Notes</h2>{!readOnly && <Button size="sm" onClick={() => setShowNoteForm(true)}>Add Note</Button>}</div>
      {recordsLoading && <LoadingState />}
      {recordsError && <ErrorState message={recordsError} onRetry={loadRecords} />}
      {!recordsLoading && !recordsError && notes.length === 0 && <EmptyState message="No notes yet." action={!readOnly && <Button size="sm" onClick={() => setShowNoteForm(true)}>Add Note</Button>} />}
      {!recordsLoading && !recordsError && notes.length > 0 && (
        <div className="flex flex-col gap-3">
          {notes.map((note) => (
            <Card key={note.id}>
              <div className="flex flex-col gap-3 sm:flex-row sm:justify-between">
                <div><p className="text-sm text-charcoal/50">{formatDate(note.date)}</p><p className="mt-1 whitespace-pre-wrap">{note.note}</p></div>
                {!readOnly && <div className="flex gap-1 sm:self-start"><Button variant="ghost" size="sm" onClick={() => setEditNote(note)}>Edit</Button><Button variant="ghost" size="sm" className="text-unpaid" onClick={() => setDeleteNoteTarget(note)}>Delete</Button></div>}
              </div>
            </Card>
          ))}
        </div>
      )}

      <details className="mt-8 rounded-xl border border-charcoal/10 bg-white px-4 py-3">
        <summary className="cursor-pointer text-sm font-medium text-charcoal/70">
          Student status history{history.length > 0 ? ` (${history.length})` : ''}
        </summary>
        <div className="mt-3 border-t border-charcoal/10 pt-3">
          {history.length === 0 ? (
            <p className="text-sm text-charcoal/50">No archive or restore events.</p>
          ) : (
            <div className="flex flex-col gap-3">
              {history.map((event) => (
                <div key={event.id} className="border-l-2 border-charcoal/10 pl-3 text-sm">
                  <div className="flex flex-col gap-1 sm:flex-row sm:items-center sm:justify-between">
                    <p className="font-medium capitalize">{event.event_type}</p>
                    <p className="text-charcoal/50">{formatEventTime(event.occurred_at)} · {event.source === 'mcp' ? 'AI agent' : 'Web app'}</p>
                  </div>
                  {event.reason && <p className="text-charcoal/70 mt-1">{event.reason}</p>}
                </div>
              ))}
            </div>
          )}
        </div>
      </details>

      {!readOnly && (
        <div className="mt-8 flex justify-end">
          <Button variant="danger" size="sm" onClick={() => setShowArchive(true)}>Archive Student</Button>
        </div>
      )}

      {showNoteForm && <NoteForm onClose={() => setShowNoteForm(false)} onSaved={loadRecords} studentId={id} />}
      {editNote && <NoteForm key={editNote.id} onClose={() => setEditNote(null)} onSaved={loadRecords} studentId={id} initial={editNote} />}
      <ConfirmDialog open={Boolean(deleteNoteTarget)} onClose={() => setDeleteNoteTarget(null)} onConfirm={handleDeleteNote} title="Delete Note" message="Are you sure you want to delete this note?" loading={deleting} />
      {showArchive && <ArchiveDialog student={student} onClose={() => setShowArchive(false)} onArchived={() => navigate('/archived-students', { replace: true })} />}
    </AppLayout>
  )
}
