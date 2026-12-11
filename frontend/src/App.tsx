import { useQuery } from "@tanstack/react-query";
import { Navigate, NavLink, Outlet, Route, Routes } from "react-router-dom";

import { api } from "./api/client";
import type { KnowledgeBase } from "./api/types";
import { useAuth } from "./auth";
import { ChatPage } from "./pages/ChatPage";
import { DocumentsPage } from "./pages/DocumentsPage";
import { EvaluationPage } from "./pages/EvaluationPage";
import { KnowledgeBaseLayout } from "./pages/KnowledgeBaseLayout";
import { KnowledgeBasesPage } from "./pages/KnowledgeBasesPage";
import { ModelsPage } from "./pages/ModelsPage";
import { RetrievalPage } from "./pages/RetrievalPage";
import { SettingsPage } from "./pages/SettingsPage";
import { SignInPage } from "./pages/SignInPage";
import { UsagePage } from "./pages/UsagePage";

export function App() {
  const { user, loading } = useAuth();
  if (loading) return <p className="center muted">Loading…</p>;
  if (!user) return <SignInPage />;
  return (
    <Routes>
      <Route element={<Shell />}>
        <Route index element={<KnowledgeBasesPage />} />
        <Route path="kb/:kbId" element={<KnowledgeBaseLayout />}>
          <Route index element={<Navigate to="chat" replace />} />
          <Route path="chat/:conversationId?" element={<ChatPage />} />
          <Route path="documents" element={<DocumentsPage />} />
          <Route path="retrieval" element={<RetrievalPage />} />
          <Route path="settings" element={<SettingsPage />} />
        </Route>
        <Route path="evaluation" element={<EvaluationPage />} />
        <Route path="models" element={<ModelsPage />} />
        <Route path="usage" element={<UsagePage />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Route>
    </Routes>
  );
}

function Shell() {
  const { user, signOut } = useAuth();
  const bases = useQuery({
    queryKey: ["knowledge-bases"],
    queryFn: () => api.get<KnowledgeBase[]>("/knowledge-bases"),
  });
  return (
    <div className="shell">
      <a className="skip-link" href="#main">
        Skip to content
      </a>
      <nav className="sidebar" aria-label="Main">
        <NavLink to="/" end className="brand">
          Nexus <mark>RAG</mark>
        </NavLink>
        <p className="nav-heading">Knowledge bases</p>
        <div className="nav-list">
          {bases.data?.map((kb) => (
            <NavLink key={kb.id} to={`/kb/${kb.id}`}>
              {kb.name}
            </NavLink>
          ))}
          <NavLink to="/" end>
            All knowledge bases
          </NavLink>
        </div>
        <p className="nav-heading">Workspace</p>
        <div className="nav-list">
          <NavLink to="/models">Models</NavLink>
          <NavLink to="/evaluation">Evaluation</NavLink>
          <NavLink to="/usage">Usage</NavLink>
        </div>
        <div className="account">
          <span title={user?.email}>{user?.display_name}</span>
          <button className="link" onClick={() => void signOut()}>
            Sign out
          </button>
        </div>
      </nav>
      <main id="main">
        <Outlet />
      </main>
    </div>
  );
}
