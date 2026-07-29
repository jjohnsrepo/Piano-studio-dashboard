import { formatDate } from '../../lib/constants'

export default function ArchivedStudentBanner({ student, className = '' }) {
  if (!student?.is_archived) return null

  return (
    <div
      className={`rounded-xl border border-charcoal/20 bg-charcoal/5 px-4 py-3 ${className}`}
      role="status"
    >
      <p className="font-semibold text-charcoal">Archived student — records are read-only</p>
      <p className="text-sm text-charcoal/60 mt-1">
        Archived {formatDate(student.archived_at?.slice(0, 10))}. Restore this student from the
        Archived Students page before making changes.
      </p>
    </div>
  )
}
