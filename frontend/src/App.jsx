import { useEffect, useState } from 'react';
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import { clearToken, getMe, getToken, logout } from './services/api';
import { ThemeProvider } from './context/ThemeContext';
import { ToastProvider } from './context/ToastContext';
import { AppShell } from './layout/AppShell';
import AuthPage from './pages/AuthPage';
import DashboardPage from './pages/DashboardPage';
import IntegrationsPage from './pages/IntegrationsPage';
import PlaygroundPage from './pages/PlaygroundPage';
import DatasetsPage from './pages/DatasetsPage';
import BenchmarksPage from './pages/BenchmarksPage';
import EvaluationResultsPage from './pages/EvaluationResultsPage';
import ComparisonPage from './pages/ComparisonPage';
import FailureAnalysisPage from './pages/FailureAnalysisPage';
import DocumentsPage from './pages/DocumentsPage';
import ReportsPage from './pages/ReportsPage';
import SettingsPage from './pages/SettingsPage';
import './App.css';

function AppRoutes() {
  const [user, setUser] = useState(null);
  const [checking, setChecking] = useState(() => Boolean(getToken()));

  useEffect(() => {
    let active = true;
    const onUnauthorized = () => setUser(null);
    window.addEventListener('raglab:unauthorized', onUnauthorized);

    if (!getToken()) {
      return () => {
        active = false;
        window.removeEventListener('raglab:unauthorized', onUnauthorized);
      };
    }

    getMe()
      .then((data) => active && setUser(data.user))
      .catch(() => {
        if (active) {
          clearToken();
          setUser(null);
        }
      })
      .finally(() => active && setChecking(false));

    return () => {
      active = false;
      window.removeEventListener('raglab:unauthorized', onUnauthorized);
    };
  }, []);

  function handleLogout() {
    logout();
    setUser(null);
  }

  if (checking) {
    return <div className="loading-screen">Initializing secure evaluation workspace…</div>;
  }

  if (!user) {
    return <AuthPage onAuthenticated={setUser} />;
  }

  return (
    <BrowserRouter>
      <Routes>
        <Route element={<AppShell user={user} onLogout={handleLogout} />}>
          <Route index element={<DashboardPage />} />
          <Route path="integrations" element={<IntegrationsPage />} />
          <Route path="playground" element={<PlaygroundPage />} />
          <Route path="datasets" element={<DatasetsPage />} />
          <Route path="benchmarks" element={<BenchmarksPage />} />
          <Route path="results" element={<EvaluationResultsPage />} />
          <Route path="results/:runId" element={<EvaluationResultsPage />} />
          <Route path="comparison" element={<ComparisonPage />} />
          <Route path="failures" element={<FailureAnalysisPage />} />
          <Route path="documents" element={<DocumentsPage />} />
          <Route path="reports" element={<ReportsPage />} />
          <Route path="settings" element={<SettingsPage />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Route>
      </Routes>
    </BrowserRouter>
  );
}

export default function App() {
  return (
    <ThemeProvider>
      <ToastProvider>
        <AppRoutes />
      </ToastProvider>
    </ThemeProvider>
  );
}
