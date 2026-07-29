import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import AppLayout, { ErrorState, LoadingState } from '../components/layout/AppLayout'
import Card from '../components/ui/Card'
import ArchivedStudentBanner from '../components/students/ArchivedStudentBanner'
import { lessonPlansApi } from '../api/client'
import { formatDate } from '../lib/constants'
import { useStudent } from '../hooks/useStudents'

const sections = [
  {
    title: 'Plan Next Lesson',
    description: 'Prepare for the upcoming lesson',
    to: 'plan',
  },
  {
    title: 'Lesson History',
    description: 'View and record lessons',
    to: 'lessons',
  },
  {
    title: 'Repertoire & Books',
    description: 'Track pieces and method-book history',
    to: 'materials',
  },
  {
    title: 'Payment Dashboard',
    description: 'Track weekly tuition',
    to: 'payments',
  },
  {
    title: 'About',
    description: 'Student info and notes',
    to: 'about',
  },
]

export default function StudentDashboardPage() {
  const { id } = useParams()
  const { student, loading, error, reload } = useStudent(id)
  const [plan, setPlan] = useState(null)
  const [planLoading, setPlanLoading] = useState(true)

  useEffect(() => {
    let active = true

    ;(async () => {
      try {
        const data = await lessonPlansApi.get(id)
        if (active) setPlan(data)
      } catch {
        if (active) setPlan(null)
      } finally {
        if (active) setPlanLoading(false)
      }
    })()

    return () => {
      active = false
    }
  }, [id])

  if (loading) {
    return (
      <AppLayout backTo="/" backLabel="Students">
        <LoadingState />
      </AppLayout>
    )
  }

  if (error || !student) {
    return (
      <AppLayout backTo="/" backLabel="Students">
        <ErrorState message={error || 'Student not found'} onRetry={reload} />
      </AppLayout>
    )
  }

  return (
    <AppLayout backTo="/" backLabel="Students" title={student.name}>
      <ArchivedStudentBanner student={student} className="mb-6" />
      {!planLoading && (
        <Link to={`/students/${id}/plan`} className="block mb-6 no-underline text-inherit">
          <Card hoverable className="border-walnut/30 bg-walnut/5">
            <p className="text-xs font-medium text-walnut uppercase tracking-wide mb-1">
              Next lesson plan
            </p>
            {plan?.scheduled_date ? (
              <p className={`text-sm mb-2 ${student.next_lesson_overdue ? 'text-unpaid font-medium' : 'text-charcoal/70'}`}>
                {student.next_lesson_overdue ? 'Scheduled lesson overdue' : 'Scheduled'}:{' '}
                {formatDate(plan.scheduled_date)}
              </p>
            ) : (
              <p className="text-sm text-charcoal/60 mb-2">No lesson scheduled</p>
            )}
            {plan?.taught && (
              <p className="text-sm text-charcoal line-clamp-2">
                <span className="text-charcoal/50">Teach:</span> {plan.taught}
              </p>
            )}
            {!plan?.taught && !plan?.homework && (
              <p className="text-sm text-charcoal/60">
                {student.is_archived ? 'Tap to view the preserved plan' : 'Tap to view or edit the plan'}
              </p>
            )}
          </Card>
        </Link>
      )}

      <p className="text-charcoal/60 mb-6">
        Select a section to {student.is_archived ? 'view' : 'manage'} this student&apos;s records.
      </p>
      <div className="grid gap-4 sm:grid-cols-1">
        {sections.map((section) => (
          <Link key={section.to} to={`/students/${id}/${section.to}`}>
            <Card hoverable className="flex items-center gap-4">
              <div className="flex-1">
                <h2 className="font-semibold text-lg text-charcoal">{section.title}</h2>
                <p className="text-sm text-charcoal/60">{section.description}</p>
              </div>
              <span className="text-walnut">→</span>
            </Card>
          </Link>
        ))}
      </div>
    </AppLayout>
  )
}
