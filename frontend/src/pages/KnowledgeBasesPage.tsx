import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";

import { api } from "../api/client";
import type { KnowledgeBase } from "../api/types";
import { Dialog, ErrorNote, Field, PageHeader } from "../components/ui";
import { formatDate } from "../format";

export function KnowledgeBasesPage() {
  const [creating, setCreating] = useState(false);
  const bases = useQuery({
    queryKey: ["knowledge-bases"],
    queryFn: () => api.get<KnowledgeBase[]>("/knowledge-bases"),
  });
  return (
    <>
      <PageHeader
        title="Knowledge bases"
        intro="Each knowledge base has its own documents, index and members."
        actions={
          <button className="primary" onClick={() => setCreating(true)}>
            New knowledge base
          </button>
        }
      />
      <ErrorNote error={bases.error} />
      {bases.data?.length === 0 && (
        <p className="empty">
          You have no knowledge bases yet. Create one, then add documents to it.
        </p>
      )}
      {!!bases.data?.length && (
        <div className="table-scroll">
          <table>
            <thead>
              <tr>
                <th>Name</th>
                <th className="number">Documents</th>
                <th>Your role</th>
                <th>Changed</th>
              </tr>
            </thead>
            <tbody>
              {bases.data.map((kb) => (
                <tr key={kb.id}>
                  <td>
                    <Link to={`/kb/${kb.id}/${kb.document_count ? "chat" : "documents"}`}>
                      {kb.name}
                    </Link>
                    {kb.description && <div className="muted">{kb.description}</div>}
                  </td>
                  <td className="number">{kb.document_count}</td>
                  <td>{kb.role}</td>
                  <td>{formatDate(kb.updated_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {creating && <CreateDialog onClose={() => setCreating(false)} />}
    </>
  );
}

function CreateDialog({ onClose }: { onClose: () => void }) {
  const queries = useQueryClient();
  const navigate = useNavigate();
  const create = useMutation({
    mutationFn: (body: { name: string; description: string }) =>
      api.post<KnowledgeBase>("/knowledge-bases", body),
    onSuccess: (kb) => {
      void queries.invalidateQueries({ queryKey: ["knowledge-bases"] });
      void navigate(`/kb/${kb.id}/documents`);
    },
  });
  return (
    <Dialog title="New knowledge base" onClose={onClose}>
      <form
        onSubmit={(event) => {
          event.preventDefault();
          const form = new FormData(event.currentTarget);
          create.mutate({
            name: String(form.get("name")),
            description: String(form.get("description")),
          });
        }}
      >
        <Field label="Name">
          <input name="name" required maxLength={120} autoFocus />
        </Field>
        <Field label="Description" hint="Optional">
          <textarea name="description" rows={3} maxLength={2000} />
        </Field>
        <ErrorNote error={create.error} />
        <button className="primary" disabled={create.isPending}>
          Create knowledge base
        </button>
      </form>
    </Dialog>
  );
}
