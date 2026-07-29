import { useCallback, useEffect, useState } from 'react'
import { useParams } from 'react-router-dom'
import { materialsApi } from '../api/client'
import AppLayout, { EmptyState, ErrorState, LoadingState } from '../components/layout/AppLayout'
import Button from '../components/ui/Button'
import Card from '../components/ui/Card'
import ConfirmDialog from '../components/ui/ConfirmDialog'
import Input from '../components/ui/Input'
import Modal, { ModalActions } from '../components/ui/Modal'
import Textarea from '../components/ui/Textarea'
import { useStudent } from '../hooks/useStudents'
import { formatDate, todayISO } from '../lib/constants'
import ArchivedStudentBanner from '../components/students/ArchivedStudentBanner'

const TYPE_LABELS = {
  piece: 'Piece',
  method_book: 'Method Book',
}

const STATUS_LABELS = {
  in_progress: 'In Progress',
  completed: 'Completed',
  dropped: 'Dropped',
}

const STATUS_CLASSES = {
  in_progress: 'bg-walnut/10 text-walnut',
  completed: 'bg-paid/10 text-paid',
  dropped: 'bg-unpaid/10 text-unpaid',
}

function SelectField({ id, label, children, ...props }) {
  return (
    <div className="flex flex-col gap-1.5">
      <label htmlFor={id} className="text-sm font-medium text-charcoal/80">
        {label}
      </label>
      <select
        id={id}
        className="rounded-lg border border-charcoal/20 bg-white px-3 py-2 text-sm min-h-[44px] focus:outline-none focus:ring-2 focus:ring-walnut/30 focus:border-walnut"
        {...props}
      >
        {children}
      </select>
    </div>
  )
}

function MaterialForm({ initial, modeLabel, onClose, onSaved, studentId }) {
  const [title, setTitle] = useState(initial?.title || '')
  const [itemType, setItemType] = useState(initial?.item_type || 'piece')
  const [composerAuthor, setComposerAuthor] = useState(initial?.composer_author || '')
  const [startedDate, setStartedDate] = useState(
    initial && 'started_date' in initial ? initial.started_date || '' : todayISO(),
  )
  const [status, setStatus] = useState(initial?.status || 'in_progress')
  const [endedDate, setEndedDate] = useState(initial?.ended_date || '')
  const [notes, setNotes] = useState(initial?.notes || '')
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState(null)

  async function handleSubmit(event) {
    event.preventDefault()
    if (!title.trim()) {
      setError('Title is required')
      return
    }
    if (status === 'in_progress' && endedDate) {
      setError('In-progress material cannot have an end date')
      return
    }
    if (startedDate && endedDate && endedDate < startedDate) {
      setError('End date cannot be earlier than start date')
      return
    }

    setSaving(true)
    setError(null)
    const payload = {
      title: title.trim(),
      item_type: itemType,
      composer_author: composerAuthor.trim() || null,
      started_date: startedDate || null,
      status,
      ended_date: status === 'in_progress' ? null : endedDate || null,
      notes: notes.trim() || null,
    }
    try {
      if (initial?.id) {
        await materialsApi.update(initial.id, payload)
      } else {
        await materialsApi.create(studentId, payload)
      }
      await onSaved()
      onClose()
    } catch (err) {
      setError(err.message)
    } finally {
      setSaving(false)
    }
  }

  return (
    <Modal open onClose={onClose} title={modeLabel || (initial?.id ? 'Edit Material' : 'Add Material')}>
      <form onSubmit={handleSubmit} className="flex flex-col gap-4">
        <Input
          id="material-title"
          label="Title"
          value={title}
          onChange={(event) => setTitle(event.target.value)}
          required
        />
        <SelectField
          id="material-type"
          label="Type"
          value={itemType}
          onChange={(event) => setItemType(event.target.value)}
        >
          <option value="piece">Piece</option>
          <option value="method_book">Method Book</option>
        </SelectField>
        <Input
          id="material-composer"
          label="Composer / Author (optional)"
          value={composerAuthor}
          onChange={(event) => setComposerAuthor(event.target.value)}
        />
        <Input
          id="material-started-date"
          label="Started Date (optional)"
          type="date"
          value={startedDate}
          onChange={(event) => setStartedDate(event.target.value)}
        />
        <SelectField
          id="material-status"
          label="Status"
          value={status}
          onChange={(event) => {
            const nextStatus = event.target.value
            setStatus(nextStatus)
            if (nextStatus === 'in_progress') setEndedDate('')
          }}
        >
          <option value="in_progress">In Progress</option>
          <option value="completed">Completed / Passed Off</option>
          <option value="dropped">Dropped Without Completing</option>
        </SelectField>
        {status !== 'in_progress' && (
          <Input
            id="material-ended-date"
            label={status === 'completed' ? 'Completed Date (optional)' : 'Stopped Date (optional)'}
            type="date"
            value={endedDate}
            onChange={(event) => setEndedDate(event.target.value)}
          />
        )}
        <Textarea
          id="material-notes"
          label="Notes (optional)"
          value={notes}
          onChange={(event) => setNotes(event.target.value)}
        />
        {error && <p className="text-sm text-unpaid">{error}</p>}
        <ModalActions>
          <Button type="button" variant="secondary" onClick={onClose} disabled={saving}>
            Cancel
          </Button>
          <Button type="submit" disabled={saving}>
            {saving ? 'Saving…' : 'Save Material'}
          </Button>
        </ModalActions>
      </form>
    </Modal>
  )
}

function MaterialCard({ material, onDelete, onEdit, onMark, onRevisit, readOnly = false }) {
  const isCurrent = material.status === 'in_progress'
  return (
    <Card as="article" data-testid={`material-${material.id}`}>
      <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2 mb-1">
            <h3 className="font-semibold text-charcoal">{material.title}</h3>
            <span className="rounded-full bg-charcoal/5 px-2 py-1 text-xs text-charcoal/70">
              {TYPE_LABELS[material.item_type]}
            </span>
            <span className={`rounded-full px-2 py-1 text-xs font-medium ${STATUS_CLASSES[material.status]}`}>
              {STATUS_LABELS[material.status]}
            </span>
          </div>
          {material.composer_author && (
            <p className="text-sm text-charcoal/60 mb-2">{material.composer_author}</p>
          )}
          <div className="flex flex-wrap gap-x-5 gap-y-1 text-sm text-charcoal/70">
            <p><span className="text-charcoal/50">Started:</span> {formatDate(material.started_date)}</p>
            {!isCurrent && (
              <p>
                <span className="text-charcoal/50">
                  {material.status === 'completed' ? 'Completed:' : 'Stopped:'}
                </span>{' '}
                {formatDate(material.ended_date)}
              </p>
            )}
          </div>
          {material.notes && <p className="text-sm mt-3 whitespace-pre-wrap">{material.notes}</p>}
        </div>
        {!readOnly && <div className="flex flex-wrap gap-1 sm:justify-end">
          {isCurrent ? (
            <>
              <Button variant="ghost" size="sm" onClick={() => onMark(material, 'completed')}>
                Mark Completed
              </Button>
              <Button variant="ghost" size="sm" onClick={() => onMark(material, 'dropped')}>
                Mark Dropped
              </Button>
            </>
          ) : (
            <Button variant="ghost" size="sm" onClick={() => onRevisit(material)}>
              Work On Again
            </Button>
          )}
          <Button variant="ghost" size="sm" onClick={() => onEdit(material)}>Edit</Button>
          <Button variant="ghost" size="sm" className="text-unpaid" onClick={() => onDelete(material)}>
            Delete
          </Button>
        </div>}
      </div>
    </Card>
  )
}

export default function StudentMaterialsPage() {
  const { id } = useParams()
  const { student, loading: studentLoading, error: studentError, reload: reloadStudent } = useStudent(id)
  const [materials, setMaterials] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)
  const [formState, setFormState] = useState(null)
  const [deleteTarget, setDeleteTarget] = useState(null)
  const [deleting, setDeleting] = useState(false)

  const load = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      setMaterials(await materialsApi.list(id))
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }, [id])

  useEffect(() => {
    let active = true
    Promise.resolve()
      .then(() => {
        if (!active) return null
        setLoading(true)
        setError(null)
        return materialsApi.list(id)
      })
      .then((data) => {
        if (active && data) setMaterials(data)
      })
      .catch((err) => {
        if (active) setError(err.message)
      })
      .finally(() => {
        if (active) setLoading(false)
      })

    return () => {
      active = false
    }
  }, [id])

  function markMaterial(material, status) {
    setFormState({
      initial: { ...material, status, ended_date: todayISO() },
      label: status === 'completed' ? 'Mark Material Completed' : 'Mark Material Dropped',
    })
  }

  function revisitMaterial(material) {
    setFormState({
      initial: {
        title: material.title,
        item_type: material.item_type,
        composer_author: material.composer_author,
        started_date: todayISO(),
        status: 'in_progress',
      },
      label: 'Start a New Study Period',
    })
  }

  async function handleDelete() {
    if (!deleteTarget) return
    setDeleting(true)
    try {
      await materialsApi.delete(deleteTarget.id)
      setDeleteTarget(null)
      await load()
    } catch (err) {
      alert(err.message)
    } finally {
      setDeleting(false)
    }
  }

  if (studentLoading) {
    return <AppLayout backTo={`/students/${id}`} backLabel="Dashboard"><LoadingState /></AppLayout>
  }
  if (studentError || !student) {
    return (
      <AppLayout backTo={`/students/${id}`} backLabel="Dashboard">
        <ErrorState message={studentError || 'Student not found'} onRetry={reloadStudent} />
      </AppLayout>
    )
  }

  const current = materials.filter((material) => material.status === 'in_progress')
  const history = materials.filter((material) => material.status !== 'in_progress')
  const completedCount = history.filter((material) => material.status === 'completed').length
  const droppedCount = history.filter((material) => material.status === 'dropped').length

  return (
    <AppLayout backTo={`/students/${id}`} backLabel="Dashboard" title="Repertoire & Books">
      <ArchivedStudentBanner student={student} className="mb-6" />
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between mb-6">
        <div>
          <p className="text-sm text-charcoal/60">{student.name}</p>
          <p className="text-sm text-charcoal/60 mt-1">
            {current.length} current · {completedCount} completed · {droppedCount} dropped
          </p>
        </div>
        {!student.is_archived && <Button onClick={() => setFormState({ initial: null, label: 'Add Material' })}>
          Add Material
        </Button>}
      </div>

      {loading && <LoadingState />}
      {error && <ErrorState message={error} onRetry={load} />}
      {!loading && !error && materials.length === 0 && (
        <EmptyState
          message="No pieces or method books recorded yet."
          action={!student.is_archived && <Button onClick={() => setFormState({ initial: null, label: 'Add Material' })}>Add First Material</Button>}
        />
      )}

      {!loading && !error && materials.length > 0 && (
        <div className="flex flex-col gap-8">
          <section>
            <h2 className="font-semibold text-lg mb-3">Current Work</h2>
            {current.length ? (
              <div className="flex flex-col gap-3">
                {current.map((material) => (
                  <MaterialCard
                    key={material.id}
                    material={material}
                    onDelete={setDeleteTarget}
                    onEdit={(value) => setFormState({ initial: value, label: 'Edit Material' })}
                    onMark={markMaterial}
                    onRevisit={revisitMaterial}
                    readOnly={student.is_archived}
                  />
                ))}
              </div>
            ) : (
              <Card className="text-sm text-charcoal/60">No material currently in progress.</Card>
            )}
          </section>

          <section>
            <h2 className="font-semibold text-lg mb-3">History</h2>
            {history.length ? (
              <div className="flex flex-col gap-3">
                {history.map((material) => (
                  <MaterialCard
                    key={material.id}
                    material={material}
                    onDelete={setDeleteTarget}
                    onEdit={(value) => setFormState({ initial: value, label: 'Edit Material' })}
                    onMark={markMaterial}
                    onRevisit={revisitMaterial}
                    readOnly={student.is_archived}
                  />
                ))}
              </div>
            ) : (
              <Card className="text-sm text-charcoal/60">No completed or dropped material yet.</Card>
            )}
          </section>
        </div>
      )}

      {formState && !student.is_archived && (
        <MaterialForm
          key={`${formState.initial?.id || 'new'}-${formState.initial?.status || 'in_progress'}`}
          initial={formState.initial}
          modeLabel={formState.label}
          onClose={() => setFormState(null)}
          onSaved={load}
          studentId={id}
        />
      )}

      {!student.is_archived && <ConfirmDialog
        open={!!deleteTarget}
        onClose={() => setDeleteTarget(null)}
        onConfirm={handleDelete}
        title="Delete Material Record"
        message={`Delete the study record for ${deleteTarget?.title}? This cannot be undone.`}
        loading={deleting}
      />}
    </AppLayout>
  )
}
