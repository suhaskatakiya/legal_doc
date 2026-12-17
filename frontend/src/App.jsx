import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import { Layout } from './components/Layout'
import { ProtectedRoute } from './components/ProtectedRoute'
import { AuthProvider } from './context/AuthContext'
import { ToastProvider } from './context/ToastContext'
import { ChatPage } from './pages/ChatPage'
import { ClauseAnalysisPage } from './pages/ClauseAnalysisPage'
import { ComparisonPage } from './pages/ComparisonPage'
import { DashboardPage } from './pages/DashboardPage'
import { DocumentLibraryPage } from './pages/DocumentLibraryPage'
import { DocumentUploadPage } from './pages/DocumentUploadPage'
import { DocumentViewerPage } from './pages/DocumentViewerPage'
import { LandingPage } from './pages/LandingPage'
import { LoginPage } from './pages/LoginPage'
import { ProcessingJobsPage } from './pages/ProcessingJobsPage'
import { RegisterPage } from './pages/RegisterPage'
import { ReportsPage } from './pages/ReportsPage'
import { RiskAnalysisPage } from './pages/RiskAnalysisPage'
import { SettingsPage } from './pages/SettingsPage'

export function App() {
  return (
    <ToastProvider>
      <AuthProvider>
        <BrowserRouter>
          <Routes>
            <Route path="/" element={<LandingPage />} />
            <Route path="/login" element={<LoginPage />} />
            <Route path="/register" element={<RegisterPage />} />

            <Route
              element={
                <ProtectedRoute>
                  <Layout />
                </ProtectedRoute>
              }
            >
              <Route path="/dashboard" element={<DashboardPage />} />
              <Route path="/upload" element={<DocumentUploadPage />} />
              <Route path="/documents" element={<DocumentLibraryPage />} />
              <Route path="/documents/:documentId" element={<DocumentViewerPage />} />
              <Route path="/jobs" element={<ProcessingJobsPage />} />
              <Route path="/chat" element={<ChatPage />} />
              <Route path="/analysis" element={<Navigate to="/analysis/clauses" replace />} />
              <Route path="/analysis/clauses" element={<ClauseAnalysisPage />} />
              <Route path="/analysis/risks" element={<RiskAnalysisPage />} />
              <Route path="/comparisons" element={<ComparisonPage />} />
              <Route path="/reports" element={<ReportsPage />} />
              <Route path="/settings" element={<SettingsPage />} />
            </Route>

            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </BrowserRouter>
      </AuthProvider>
    </ToastProvider>
  )
}

export default App
