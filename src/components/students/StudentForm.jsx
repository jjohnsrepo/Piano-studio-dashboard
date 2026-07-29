import { useState } from 'react'
import { studentsApi } from '../../api/client'
import Button from '../ui/Button'
import Input from '../ui/Input'
import Textarea from '../ui/Textarea'
import Modal, { ModalActions } from '../ui/Modal'
import { todayISO } from '../../lib/constants'

export default function StudentForm({ open, onClose, onSaved }) {
  const [name, setName] = useState('')
  const [age, setAge] = useState('')
  const [parentName, setParentName] = useState('')
  const [firstLessonDate, setFirstLessonDate] = useState(todayISO())
  const [rate, setRate] = useState('')
  const [lessonLength, setLessonLength] = useState('')
  const [lessonInterval, setLessonInterval] = useState('weekly')
  const [outOfTeachingRange, setOutOfTeachingRange] = useState(false)
  const [travelFeeAmount, setTravelFeeAmount] = useState('')
  const [additionalNotes, setAdditionalNotes] = useState('')
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState(null)

  function reset() {
    setName('')
    setAge('')
    setParentName('')
    setFirstLessonDate(todayISO())
    setRate('')
    setLessonLength('')
    setLessonInterval('weekly')
    setOutOfTeachingRange(false)
    setTravelFeeAmount('')
    setAdditionalNotes('')
    setError(null)
  }

  function handleClose() {
    reset()
    onClose()
  }

  async function handleSubmit(e) {
    e.preventDefault()
    if (!name.trim()) {
      setError('Student name is required')
      return
    }
    setSaving(true)
    setError(null)
    try {
      await studentsApi.create({
        name: name.trim(),
        age: age ? parseInt(age, 10) : null,
        parent_name: parentName.trim() || null,
        first_lesson_date: firstLessonDate || null,
        rate: rate !== '' ? parseFloat(rate) : null,
        lesson_length: lessonLength !== '' ? parseInt(lessonLength, 10) : null,
        lesson_interval: lessonInterval,
        out_of_teaching_range: outOfTeachingRange,
        travel_fee_amount:
          outOfTeachingRange && travelFeeAmount !== ''
            ? parseFloat(travelFeeAmount)
            : null,
        additional_notes: additionalNotes.trim() || null,
      })
      reset()
      onSaved()
      onClose()
    } catch (err) {
      setError(err.message)
    } finally {
      setSaving(false)
    }
  }

  return (
    <Modal open={open} onClose={handleClose} title="Add Student">
      <form onSubmit={handleSubmit} className="flex flex-col gap-4">
        <Input
          id="student-name"
          label="Student Name *"
          value={name}
          onChange={(e) => setName(e.target.value)}
          required
        />
        <Input
          id="student-age"
          label="Age"
          type="number"
          min="1"
          max="120"
          value={age}
          onChange={(e) => setAge(e.target.value)}
        />
        <Input
          id="parent-name"
          label="Parent/Guardian Name"
          value={parentName}
          onChange={(e) => setParentName(e.target.value)}
        />
        <Input
          id="first-lesson"
          label="First Lesson Date"
          type="date"
          value={firstLessonDate}
          onChange={(e) => setFirstLessonDate(e.target.value)}
        />
        <Input
          id="student-rate"
          label="Rate ($ per lesson)"
          type="number"
          min="0"
          step="0.01"
          placeholder="0.00"
          value={rate}
          onChange={(e) => setRate(e.target.value)}
        />
        <Input
          id="student-lesson-length"
          label="Lesson Length (minutes)"
          type="number"
          min="1"
          step="1"
          placeholder="30"
          value={lessonLength}
          onChange={(e) => setLessonLength(e.target.value)}
        />
        <div className="flex flex-col gap-1.5">
          <label htmlFor="lesson-interval" className="text-sm font-medium text-charcoal/80">
            Typical frequency
          </label>
          <select
            id="lesson-interval"
            value={lessonInterval}
            onChange={(e) => setLessonInterval(e.target.value)}
            className="rounded-lg border border-charcoal/20 bg-white px-3 py-2 text-sm min-h-[44px] focus:outline-none focus:ring-2 focus:ring-walnut/30 focus:border-walnut"
          >
            <option value="weekly">Weekly</option>
            <option value="biweekly">Bi-weekly</option>
          </select>
        </div>
        <label className="flex items-center gap-3 min-h-[44px] cursor-pointer">
          <input
            type="checkbox"
            checked={outOfTeachingRange}
            onChange={(e) => setOutOfTeachingRange(e.target.checked)}
            className="w-5 h-5 accent-walnut cursor-pointer"
          />
          <span className="text-sm text-charcoal">Out of teaching range</span>
        </label>
        {outOfTeachingRange && (
          <Input
            id="student-travel-fee"
            label="Travel fee ($ per month)"
            type="number"
            min="0"
            step="0.01"
            placeholder="0.00"
            value={travelFeeAmount}
            onChange={(e) => setTravelFeeAmount(e.target.value)}
          />
        )}
        <Textarea
          id="additional-notes"
          label="Additional Notes"
          value={additionalNotes}
          onChange={(e) => setAdditionalNotes(e.target.value)}
        />
        {error && <p className="text-sm text-unpaid">{error}</p>}
        <ModalActions>
          <Button type="button" variant="secondary" onClick={handleClose} disabled={saving}>
            Cancel
          </Button>
          <Button type="submit" disabled={saving}>
            {saving ? 'Saving…' : 'Add Student'}
          </Button>
        </ModalActions>
      </form>
    </Modal>
  )
}
