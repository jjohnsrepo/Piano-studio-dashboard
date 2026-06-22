import { BrowserRouter, Routes, Route } from 'react-router-dom'
import StudentListPage from './pages/StudentListPage'
import StudentDashboardPage from './pages/StudentDashboardPage'
import LessonHistoryPage from './pages/LessonHistoryPage'
import LessonPlanPage from './pages/LessonPlanPage'
import PaymentDashboardPage from './pages/PaymentDashboardPage'
import AboutPage from './pages/AboutPage'

function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/" element={<StudentListPage />} />
        <Route path="/students/:id" element={<StudentDashboardPage />} />
        <Route path="/students/:id/plan" element={<LessonPlanPage />} />
        <Route path="/students/:id/lessons" element={<LessonHistoryPage />} />
        <Route path="/students/:id/payments" element={<PaymentDashboardPage />} />
        <Route path="/students/:id/about" element={<AboutPage />} />
      </Routes>
    </BrowserRouter>
  )
}

export default App
