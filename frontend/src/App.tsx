import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import { InboxPage } from './pages/InboxPage'
import { EmailDetailEmpty, EmailDetailPage } from './pages/EmailDetailPage'
import './App.css'

export default function App() {
  return (
    <BrowserRouter>
      <div className="app-shell">
        <header className="app-bar">
          <div className="brand">
            <span className="brand-mark" aria-hidden />
            <div>
              <strong>Email Intelligence</strong>
              <span className="brand-sub">Certainty inbox triage</span>
            </div>
          </div>
        </header>
        <Routes>
          <Route path="/" element={<InboxPage />}>
            <Route index element={<EmailDetailEmpty />} />
            <Route path="emails/:emailId" element={<EmailDetailPage />} />
          </Route>
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </div>
    </BrowserRouter>
  )
}
