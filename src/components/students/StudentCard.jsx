import { Link } from 'react-router-dom'
import Card from '../ui/Card'
import Button from '../ui/Button'
import { formatDate } from '../../lib/constants'

export default function StudentCard({ student, onDelete }) {
  return (
    <Card hoverable className="flex items-start justify-between gap-4">
      <Link
        to={`/students/${student.id}`}
        className="flex-1 min-h-[44px] text-left no-underline text-inherit"
      >
        <div className="flex items-center gap-2 flex-wrap">
          <h3 className="font-semibold text-charcoal text-lg">{student.name}</h3>
          <span
            className={`text-xs font-medium px-2 py-0.5 rounded-full ${
              student.current_week_paid
                ? 'bg-paid/10 text-paid'
                : 'bg-unpaid/10 text-unpaid'
            }`}
          >
            {student.current_week_paid ? 'No overdue payments' : 'Payment overdue'}
          </span>
        </div>
        <div className="text-sm text-charcoal/60 mt-1 flex flex-wrap gap-x-4 gap-y-1">
          {student.next_lesson_date && (
            <span className="text-walnut font-medium">
              Next lesson: {formatDate(student.next_lesson_date)}
            </span>
          )}
          {student.age != null && <span>Age {student.age}</span>}
          {student.rate != null && (
            <span>${Number(student.rate).toFixed(2)} / lesson</span>
          )}
          {student.lesson_length != null && (
            <span>{student.lesson_length} min</span>
          )}
        </div>
      </Link>
      <Button
        variant="ghost"
        size="sm"
        className="text-unpaid shrink-0"
        onClick={(e) => {
          e.preventDefault()
          onDelete(student)
        }}
      >
        Delete
      </Button>
    </Card>
  )
}
