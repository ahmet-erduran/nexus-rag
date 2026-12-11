import { useQuery } from "@tanstack/react-query";
import { NavLink, Outlet, useOutletContext, useParams } from "react-router-dom";

import { api } from "../api/client";
import type { KnowledgeBase } from "../api/types";
import { ErrorNote } from "../components/ui";

export function KnowledgeBaseLayout() {
  const { kbId } = useParams();
  const kb = useQuery({
    queryKey: ["knowledge-base", kbId],
    queryFn: () => api.get<KnowledgeBase>(`/knowledge-bases/${kbId}`),
  });
  if (kb.error) return <ErrorNote error={kb.error} />;
  if (!kb.data) return <p className="muted">Loading…</p>;
  return (
    <>
      <header className="kb-header">
        <h1>{kb.data.name}</h1>
        <nav className="tabs" aria-label="Knowledge base">
          <NavLink to="chat">Chat</NavLink>
          <NavLink to="documents">Documents</NavLink>
          <NavLink to="retrieval">Retrieval debugger</NavLink>
          <NavLink to="settings">Settings</NavLink>
        </nav>
      </header>
      {/* The key discards drafts and streams when another knowledge base is opened. */}
      <Outlet key={kb.data.id} context={kb.data} />
    </>
  );
}

export const useKnowledgeBase = () => useOutletContext<KnowledgeBase>();
