import { Link } from 'react-router-dom'
import Card from '../ui/Card'
import Button from '../ui/Button'
import { formatDate, isThisWeek } from '../../lib/constants'

export default function StudentCard({ student, onDelete }) {
  const lessonThisWeek =
    student.next_lesson_date && isThisWeek(student.next_lesson_date)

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
              student.has_overdue_payments
                ? 'bg-unpaid/10 text-unpaid'
                : 'bg-paid/10 text-paid'
            }`}
          >
            {student.has_overdue_payments ? 'Payment overdue' : 'No overdue payments'}
          </span>
        </div>
        <div className="text-sm text-charcoal/60 mt-1 flex flex-wrap gap-x-4 gap-y-1">
          {student.next_lesson_date ? (
            <span className={`${student.next_lesson_overdue ? 'text-unpaid' : 'text-walnut'} font-medium flex items-center gap-2 flex-wrap`}>
              {student.next_lesson_overdue ? 'Scheduled lesson overdue' : 'Next lesson'}: {formatDate(student.next_lesson_date)}
              {lessonThisWeek && (
                <span className="text-xs font-semibold text-walnut bg-walnut/10 rounded-full px-2 py-0.5">
                  This week
                </span>
              )}
            </span>
          ) : (
            <span className="text-charcoal/50">No lesson scheduled</span>
          )}
          {student.age != null && <span>Age {student.age}</span>}
          {student.rate != null && (
            <span>
              ${Number(student.rate).toFixed(2)} / lesson
              {student.lesson_interval === 'biweekly' && (
                  <span className="text-charcoal/50"> · Typically bi-weekly</span>
              )}
            </span>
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
