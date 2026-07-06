import { useState } from 'react'
import AppLayout, { EmptyState, ErrorState, LoadingState } from '../components/layout/AppLayout'
import StudentCard from '../components/students/StudentCard'
import StudentForm from '../components/students/StudentForm'
import ConfirmDialog from '../components/ui/ConfirmDialog'
import Button from '../components/ui/Button'
import Input from '../components/ui/Input'
import { useStudents } from '../hooks/useStudents'
import { studentsApi } from '../api/client'
import { isThisWeek } from '../lib/constants'

export default function StudentListPage() {
  const { students, loading, error, reload } = useStudents()
  const [search, setSearch] = useState('')
  const [showForm, setShowForm] = useState(false)
  const [deleteTarget, setDeleteTarget] = useState(null)
  const [deleting, setDeleting] = useState(false)

  const filtered = students.filter((s) =>
    s.name.toLowerCase().includes(search.toLowerCase())
  )

  const studentsThisWeek = students.filter(
    (s) => s.next_lesson_date && isThisWeek(s.next_lesson_date)
  )
  const lessonsThisWeek = studentsThisWeek.length
  const incomeThisWeek = studentsThisWeek.reduce(
    (sum, s) => sum + (s.rate != null ? Number(s.rate) : 0),
    0
  )

  async function handleDelete() {
    if (!deleteTarget) return
    setDeleting(true)
    try {
      await studentsApi.delete(deleteTarget.id)
      setDeleteTarget(null)
      reload()
    } catch (err) {
      alert(err.message)
    } finally {
      setDeleting(false)
    }
  }

  return (
    <AppLayout>
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 mb-6">
        <div>
          <h1 className="text-2xl font-semibold text-charcoal">Students</h1>
          <p className="text-charcoal/60 text-sm mt-1">Manage your piano studio students</p>
          {!loading && !error && (
            <p className="text-walnut text-sm font-medium mt-1">
              {lessonsThisWeek} lesson{lessonsThisWeek === 1 ? '' : 's'} scheduled this week
              {lessonsThisWeek > 0 && (
                <span className="text-charcoal/70 font-normal">
                  {' '}
                  · ${incomeThisWeek.toFixed(2)} estimated income
                </span>
              )}
            </p>
          )}
        </div>
        <Button onClick={() => setShowForm(true)}>Add Student</Button>
      </div>

      <div className="mb-6">
        <Input
          id="search"
          placeholder="Search students…"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
        />
      </div>

      {loading && <LoadingState />}
      {error && <ErrorState message={error} onRetry={reload} />}

      {!loading && !error && filtered.length === 0 && (
        <EmptyState
          message={search ? 'No students match your search.' : 'No students yet. Add your first student to get started.'}
          action={
            !search && (
              <Button onClick={() => setShowForm(true)}>Add Student</Button>
            )
          }
        />
      )}

      {!loading && !error && filtered.length > 0 && (
        <div className="flex flex-col gap-3">
          {filtered.map((student) => (
            <StudentCard
              key={student.id}
              student={student}
              onDelete={setDeleteTarget}
            />
          ))}
        </div>
      )}

      <StudentForm
        open={showForm}
        onClose={() => setShowForm(false)}
        onSaved={reload}
      />

      <ConfirmDialog
        open={!!deleteTarget}
        onClose={() => setDeleteTarget(null)}
        onConfirm={handleDelete}
        title="Delete Student"
        message={`Are you sure you want to delete ${deleteTarget?.name}? This will also remove all their lessons, payments, and notes.`}
        loading={deleting}
      />
    </AppLayout>
  )
}
