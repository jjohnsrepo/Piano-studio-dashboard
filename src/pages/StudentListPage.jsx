import { useCallback, useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { studentsApi } from '../api/client'
import AppLayout, { EmptyState, ErrorState, LoadingState } from '../components/layout/AppLayout'
import StudentCard from '../components/students/StudentCard'
import StudentForm from '../components/students/StudentForm'
import Button from '../components/ui/Button'
import Input from '../components/ui/Input'
import { isThisWeek } from '../lib/constants'

export default function StudentListPage() {
  const [students, setStudents] = useState([])
  const [archivedCount, setArchivedCount] = useState(0)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)
  const [search, setSearch] = useState('')
  const [showForm, setShowForm] = useState(false)

  const reload = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const [active, archived] = await Promise.all([
        studentsApi.list('', 'active'),
        studentsApi.list('', 'archived'),
      ])
      setStudents(active)
      setArchivedCount(archived.length)
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    let active = true
    Promise.all([studentsApi.list('', 'active'), studentsApi.list('', 'archived')])
      .then(([current, archived]) => {
        if (!active) return
        setStudents(current)
        setArchivedCount(archived.length)
      })
      .catch((err) => {
        if (active) setError(err.message)
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => { active = false }
  }, [])

  const normalizedSearch = search.trim().toLowerCase()
  const filtered = useMemo(
    () => students.filter((student) => student.name.toLowerCase().includes(normalizedSearch)),
    [students, normalizedSearch],
  )
  const studentsThisWeek = students.filter(
    (student) => student.next_lesson_date && isThisWeek(student.next_lesson_date),
  )
  const incomeThisWeek = studentsThisWeek.reduce(
    (sum, student) => sum + (student.rate != null ? Number(student.rate) : 0),
    0,
  )

  return (
    <AppLayout>
      <div className="flex flex-col sm:flex-row sm:items-start justify-between gap-4 mb-6">
        <div>
          <h1 className="text-2xl font-semibold text-charcoal">Students</h1>
          <p className="text-charcoal/60 text-sm mt-1">Manage your piano studio students</p>
          {!loading && !error && (
            <p className="text-walnut text-sm font-medium mt-1">
              {studentsThisWeek.length} lesson{studentsThisWeek.length === 1 ? '' : 's'} scheduled this week
              {studentsThisWeek.length > 0 && <span className="text-charcoal/70 font-normal"> · ${incomeThisWeek.toFixed(2)} estimated income</span>}
            </p>
          )}
        </div>
        <div className="flex items-center gap-2">
          <Link to="/archived-students">
            <Button variant="ghost" size="sm" className="text-charcoal/60">
              Archived{archivedCount > 0 ? ` (${archivedCount})` : ''}
            </Button>
          </Link>
          <Button onClick={() => setShowForm(true)}>Add Student</Button>
        </div>
      </div>

      <Input id="search" placeholder="Search students…" value={search} onChange={(event) => setSearch(event.target.value)} className="mb-6" />

      {loading && <LoadingState />}
      {error && <ErrorState message={error} onRetry={reload} />}
      {!loading && !error && filtered.length > 0 && (
        <div className="flex flex-col gap-3">
          {filtered.map((student) => <StudentCard key={student.id} student={student} />)}
        </div>
      )}
      {!loading && !error && filtered.length === 0 && (
        <EmptyState
          message={normalizedSearch ? 'No students match your search.' : 'No active students yet.'}
          action={!normalizedSearch && <Button onClick={() => setShowForm(true)}>Add Student</Button>}
        />
      )}

      <StudentForm open={showForm} onClose={() => setShowForm(false)} onSaved={reload} />
    </AppLayout>
  )
}
