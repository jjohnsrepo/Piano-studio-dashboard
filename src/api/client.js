async function request(path, options = {}) {
  const res = await fetch(path, {
    headers: { 'Content-Type': 'application/json', ...options.headers },
    ...options,
  })

  if (res.status === 204) return null

  if (!res.ok) {
    const err = await res.json().catch(() => ({}))
    const detail = err.detail
    const message = Array.isArray(detail)
      ? detail
          .map((item) => {
            const field = Array.isArray(item.loc)
              ? item.loc.filter((part) => part !== 'body').join('.')
              : ''
            return [field, item.msg].filter(Boolean).join(': ')
          })
          .filter(Boolean)
          .join('; ')
      : typeof detail === 'string'
        ? detail
        : detail?.message
    throw new Error(message || `Request failed: ${res.status}`)
  }

  return res.json()
}

export const studentsApi = {
  list: (search, status = 'active') => {
    const params = new URLSearchParams({ status })
    if (search) params.set('search', search)
    return request(`/api/students?${params.toString()}`)
  },
  get: (id) => request(`/api/students/${id}`),
  create: (data) => request('/api/students', { method: 'POST', body: JSON.stringify(data) }),
  update: (id, data) => request(`/api/students/${id}`, { method: 'PUT', body: JSON.stringify(data) }),
  archive: (id, reason = null) =>
    request(`/api/students/${id}/archive`, {
      method: 'POST',
      body: JSON.stringify({ reason: reason?.trim() || null }),
    }),
  restore: (id, reason = null) =>
    request(`/api/students/${id}/restore`, {
      method: 'POST',
      body: JSON.stringify({ reason: reason?.trim() || null }),
    }),
  statusHistory: (id) => request(`/api/students/${id}/status-history`),
  permanentDelete: (id, confirmationName) =>
    request(`/api/students/${id}`, {
      method: 'DELETE',
      body: JSON.stringify({ confirmation_name: confirmationName }),
    }),
}

export const lessonsApi = {
  list: (studentId) => request(`/api/students/${studentId}/lessons`),
  create: (studentId, data) =>
    request(`/api/students/${studentId}/lessons`, { method: 'POST', body: JSON.stringify(data) }),
  update: (id, data) => request(`/api/lessons/${id}`, { method: 'PUT', body: JSON.stringify(data) }),
  delete: (id) => request(`/api/lessons/${id}`, { method: 'DELETE' }),
}

export const paymentsApi = {
  list: (studentId, year) => request(`/api/students/${studentId}/payments?year=${year}`),
  update: (studentId, year, month, week, data) =>
    request(`/api/students/${studentId}/payments/${year}/${month}/${week}`, {
      method: 'PUT',
      body: JSON.stringify(data),
    }),
  updateTravelFee: (studentId, year, month, data) =>
    request(`/api/students/${studentId}/travel-fees/${year}/${month}`, {
      method: 'PUT',
      body: JSON.stringify(data),
    }),
}

export const lessonPlansApi = {
  get: (studentId) => request(`/api/students/${studentId}/lesson-plan`),
  save: (studentId, data) =>
    request(`/api/students/${studentId}/lesson-plan`, {
      method: 'PUT',
      body: JSON.stringify(data),
    }),
  delete: (studentId) =>
    request(`/api/students/${studentId}/lesson-plan`, { method: 'DELETE' }),
}

export const notesApi = {
  list: (studentId) => request(`/api/students/${studentId}/notes`),
  create: (studentId, data) =>
    request(`/api/students/${studentId}/notes`, { method: 'POST', body: JSON.stringify(data) }),
  update: (id, data) => request(`/api/notes/${id}`, { method: 'PUT', body: JSON.stringify(data) }),
  delete: (id) => request(`/api/notes/${id}`, { method: 'DELETE' }),
}

export const materialsApi = {
  list: (studentId) => request(`/api/students/${studentId}/materials`),
  create: (studentId, data) =>
    request(`/api/students/${studentId}/materials`, {
      method: 'POST',
      body: JSON.stringify(data),
    }),
  update: (id, data) =>
    request(`/api/materials/${id}`, { method: 'PUT', body: JSON.stringify(data) }),
  delete: (id) => request(`/api/materials/${id}`, { method: 'DELETE' }),
}
