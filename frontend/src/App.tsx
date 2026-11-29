import React from 'react';
import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom';
import { AuthProvider } from './context/AuthContext';
import { AppLayout } from './components/layout/AppLayout';
import { ErrorBoundary } from './components/common/ErrorBoundary';

// 10 Core Product Experience Pages
import { OverviewPage } from './pages/OverviewPage';
import { SearchPage } from './pages/SearchPage';
import { ChatPage } from './pages/ChatPage';
import { DecisionsPage } from './pages/DecisionsPage';
import { HistoryPage } from './pages/HistoryPage';
import { ProjectsPage } from './pages/ProjectsPage';
import { KnowledgeGraphPage } from './pages/KnowledgeGraphPage';
import { EvidencePage } from './pages/EvidencePage';
import { ReviewCenterPage } from './pages/ReviewCenterPage';
import { AlertsPage } from './pages/AlertsPage';
import { SettingsPage } from './pages/SettingsPage';
import { LoginPage } from './pages/LoginPage';

export const App: React.FC = () => {
  return (
    <ErrorBoundary>
      <AuthProvider>
        <BrowserRouter>
          <Routes>
            <Route path="/login" element={<LoginPage />} />
            <Route path="/" element={<AppLayout />}>
              <Route index element={<OverviewPage />} />
              <Route path="search" element={<SearchPage />} />
              <Route path="chat" element={<ChatPage />} />
              <Route path="decisions" element={<DecisionsPage />} />
              <Route path="history" element={<HistoryPage />} />
              <Route path="projects" element={<ProjectsPage />} />
              <Route path="organization" element={<Navigate to="/projects" replace />} />
              <Route path="graph" element={<KnowledgeGraphPage />} />
              <Route path="evidence" element={<EvidencePage />} />
              <Route path="reviews" element={<ReviewCenterPage />} />
              <Route path="alerts" element={<AlertsPage />} />
              <Route path="settings" element={<SettingsPage />} />
              <Route path="*" element={<Navigate to="/" replace />} />
            </Route>
          </Routes>
        </BrowserRouter>
      </AuthProvider>
    </ErrorBoundary>
  );
};

export default App;
