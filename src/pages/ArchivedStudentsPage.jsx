import { useCallback, useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { studentsApi } from '../api/client'
import AppLayout, { EmptyState, ErrorState, LoadingState } from '../components/layout/AppLayout'
import Button from '../components/ui/Button'
import Card from '../components/ui/Card'
import Input from '../components/ui/Input'
import Modal, { ModalActions } from '../components/ui/Modal'
import Textarea from '../components/ui/Textarea'
import { formatDate } from '../lib/constants'

function RestoreDialog({ student, onClose, onRestored }) {
  const [reason, setReason] = useState('')
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState(null)

  async function handleSubmit(event) {
    event.preventDefault()
    setSaving(true)
    setError(null)
    try {
      await studentsApi.restore(student.id, reason)
      await onRestored()
      onClose()
    } catch (err) {
      setError(err.message)
    } finally {
      setSaving(false)
    }
  }

  return (
    <Modal open onClose={onClose} title={`Restore ${student.name}`}>
      <form onSubmit={handleSubmit}>
        <p className="text-sm text-charcoal/70 mb-4">
          This returns the student to the active teaching pool and reactivates their preserved lesson plan.
        </p>
        <Textarea id="restore-reason" label="Reason (optional)" value={reason} onChange={(event) => setReason(event.target.value)} maxLength={500} />
        {error && <p className="text-sm text-unpaid mt-3">{error}</p>}
        <ModalActions>
          <Button variant="secondary" onClick={onClose} disabled={saving}>Cancel</Button>
          <Button type="submit" disabled={saving}>{saving ? 'Restoring…' : 'Restore Student'}</Button>
        </ModalActions>
      </form>
    </Modal>
  )
}

function PermanentDeleteDialog({ student, onClose, onDeleted }) {
  const [confirmation, setConfirmation] = useState('')
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState(null)
  const matches = confirmation === student.name

  async function handleSubmit(event) {
    event.preventDefault()
    if (!matches) return
    setSaving(true)
    setError(null)
    try {
      await studentsApi.permanentDelete(student.id, confirmation)
      await onDeleted()
      onClose()
    } catch (err) {
      setError(err.message)
    } finally {
      setSaving(false)
    }
  }

  return (
    <Modal open onClose={onClose} title={`Permanently delete ${student.name}?`}>
      <form onSubmit={handleSubmit}>
        <div className="rounded-lg border border-unpaid/30 bg-unpaid/5 p-4 text-sm text-charcoal/80">
          This permanently erases the student and every related record. This cannot be undone.
        </div>
        <Input id="confirmation-name" label={`Type ${student.name} to confirm`} value={confirmation} onChange={(event) => setConfirmation(event.target.value)} autoComplete="off" className="mt-4" />
        {error && <p className="text-sm text-unpaid mt-3">{error}</p>}
        <ModalActions>
          <Button variant="secondary" onClick={onClose} disabled={saving}>Cancel</Button>
          <Button variant="danger" type="submit" disabled={!matches || saving}>{saving ? 'Deleting…' : 'Permanently Delete'}</Button>
        </ModalActions>
      </form>
    </Modal>
  )
}

export default function ArchivedStudentsPage() {
  const [students, setStudents] = useState([])
  const [search, setSearch] = useState('')
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)
  const [restoreTarget, setRestoreTarget] = useState(null)
  const [deleteTarget, setDeleteTarget] = useState(null)

  const reload = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      setStudents(await studentsApi.list('', 'archived'))
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    let active = true
    studentsApi.list('', 'archived')
      .then((data) => { if (active) setStudents(data) })
      .catch((err) => { if (active) setError(err.message) })
      .finally(() => { if (active) setLoading(false) })
    return () => { active = false }
  }, [])

  const normalizedSearch = search.trim().toLowerCase()
  const filtered = useMemo(
    () => students.filter((student) => student.name.toLowerCase().includes(normalizedSearch)),
    [students, normalizedSearch],
  )

  return (
    <AppLayout backTo="/" backLabel="Students" title="Archived Students">
      <p className="text-sm text-charcoal/60 mb-6">
        Archived students are preserved and read-only until restored.
      </p>
      <Input id="archived-search" placeholder="Search archived students…" value={search} onChange={(event) => setSearch(event.target.value)} className="mb-6" />

      {loading && <LoadingState />}
      {error && <ErrorState message={error} onRetry={reload} />}
      {!loading && !error && filtered.length === 0 && (
        <EmptyState message={normalizedSearch ? 'No archived students match your search.' : 'No archived students.'} />
      )}
      {!loading && !error && filtered.length > 0 && (
        <div className="flex flex-col gap-3">
          {filtered.map((student) => (
            <Card key={student.id} className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
              <div>
                <h2 className="font-semibold text-lg text-charcoal">{student.name}</h2>
                <p className="text-sm text-charcoal/60 mt-1">Archived {formatDate(student.archived_at?.slice(0, 10))}</p>
              </div>
              <div className="flex flex-wrap gap-2">
                <Link to={`/students/${student.id}`}><Button variant="secondary" size="sm">View Records</Button></Link>
                <Button size="sm" onClick={() => setRestoreTarget(student)}>Restore</Button>
                <Button variant="danger" size="sm" onClick={() => setDeleteTarget(student)}>Permanently Delete</Button>
              </div>
            </Card>
          ))}
        </div>
      )}

      {restoreTarget && <RestoreDialog student={restoreTarget} onClose={() => setRestoreTarget(null)} onRestored={reload} />}
      {deleteTarget && <PermanentDeleteDialog student={deleteTarget} onClose={() => setDeleteTarget(null)} onDeleted={reload} />}
    </AppLayout>
  )
}
