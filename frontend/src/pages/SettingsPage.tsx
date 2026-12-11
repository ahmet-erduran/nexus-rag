import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useNavigate } from "react-router-dom";

import { api } from "../api/client";
import type { ChunkStrategy, KnowledgeBase, Member } from "../api/types";
import { RetrievalFields } from "../components/RetrievalFields";
import { ErrorNote, Field } from "../components/ui";
import { useKnowledgeBase } from "./KnowledgeBaseLayout";

export function SettingsPage() {
  const kb = useKnowledgeBase();
  return (
    <div className="settings">
      {kb.role === "owner" ? (
        <>
          <GeneralForm kb={kb} />
          <Members kb={kb} />
          <DangerZone kb={kb} />
        </>
      ) : (
        <>
          <p className="note">Only the owner can change the settings of this knowledge base.</p>
          <Members kb={kb} />
        </>
      )}
    </div>
  );
}

function GeneralForm({ kb }: { kb: KnowledgeBase }) {
  const queries = useQueryClient();
  const [name, setName] = useState(kb.name);
  const [description, setDescription] = useState(kb.description);
  const [chunking, setChunking] = useState(kb.chunking);
  const [retrieval, setRetrieval] = useState(kb.retrieval);
  const refresh = () =>
    Promise.all(
      ["knowledge-base", "knowledge-bases", "documents"].map((key) =>
        queries.invalidateQueries({ queryKey: [key] }),
      ),
    );
  const save = useMutation({
    mutationFn: () =>
      api.patch(`/knowledge-bases/${kb.id}`, { name, description, chunking, retrieval }),
    onSuccess: refresh,
  });
  const reindex = useMutation({
    mutationFn: () => api.post<{ documents: number }>(`/knowledge-bases/${kb.id}/reindex`),
    onSuccess: refresh,
  });
  return (
    <form
      className="panel"
      onSubmit={(event) => {
        event.preventDefault();
        save.mutate();
      }}
    >
      <h2>General</h2>
      <Field label="Name">
        <input
          required
          maxLength={120}
          value={name}
          onChange={(event) => setName(event.target.value)}
        />
      </Field>
      <Field label="Description">
        <textarea
          rows={2}
          maxLength={2000}
          value={description}
          onChange={(event) => setDescription(event.target.value)}
        />
      </Field>

      <h2>Splitting documents</h2>
      <p className="muted">Applies to new uploads. Re-index to apply it to existing documents.</p>
      <div className="field-grid">
        <Field label="Strategy">
          <select
            value={chunking.strategy}
            onChange={(event) =>
              setChunking({ ...chunking, strategy: event.target.value as ChunkStrategy })
            }
          >
            <option value="section">By section</option>
            <option value="recursive">By paragraph, then sentence</option>
            <option value="sentence">By sentence</option>
            <option value="fixed">Fixed size</option>
          </select>
        </Field>
        <Field label="Passage size in tokens">
          <input
            type="number"
            required
            min={32}
            max={420}
            value={chunking.chunk_size || ""}
            onChange={(event) =>
              setChunking({ ...chunking, chunk_size: event.target.valueAsNumber })
            }
          />
        </Field>
        <Field label="Overlap in tokens" hint="At most half of the passage size">
          <input
            type="number"
            required
            min={0}
            max={Math.floor(chunking.chunk_size / 2) || 0}
            value={Number.isNaN(chunking.chunk_overlap) ? "" : chunking.chunk_overlap}
            onChange={(event) =>
              setChunking({ ...chunking, chunk_overlap: event.target.valueAsNumber })
            }
          />
        </Field>
      </div>

      <h2>Retrieval</h2>
      <RetrievalFields value={retrieval} onChange={setRetrieval} />
      <p className="muted">Embedding model: {kb.embedding_model}</p>

      <ErrorNote error={save.error ?? reindex.error} />
      <div className="actions">
        <button className="primary" disabled={save.isPending}>
          Save settings
        </button>
        <button
          type="button"
          disabled={reindex.isPending || kb.document_count === 0}
          onClick={() => reindex.mutate()}
        >
          Re-index all documents
        </button>
        <span role="status" className="muted">
          {save.isSuccess && "Settings saved. "}
          {reindex.data && `Processing ${reindex.data.documents} documents again.`}
        </span>
      </div>
    </form>
  );
}

function Members({ kb }: { kb: KnowledgeBase }) {
  const queries = useQueryClient();
  const key = ["members", kb.id];
  const url = `/knowledge-bases/${kb.id}/members`;
  const members = useQuery({ queryKey: key, queryFn: () => api.get<Member[]>(url) });
  const refresh = () => queries.invalidateQueries({ queryKey: key });
  const save = useMutation({
    mutationFn: (body: { email: string; role: string }) => api.put(url, body),
    onSuccess: refresh,
  });
  const remove = useMutation({
    mutationFn: (id: string) => api.delete(`${url}/${id}`),
    onSuccess: refresh,
  });
  return (
    <section className="panel">
      <h2>Members</h2>
      <ErrorNote error={members.error ?? save.error ?? remove.error} />
      <table>
        <tbody>
          {members.data?.map((member) => (
            <tr key={member.user_id}>
              <td>
                {member.display_name}
                <div className="muted">{member.email}</div>
              </td>
              <td>{member.role}</td>
              <td className="row-actions">
                {kb.role === "owner" && member.role !== "owner" && (
                  <button className="link" onClick={() => remove.mutate(member.user_id)}>
                    Remove
                  </button>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      {kb.role === "owner" && (
        <form
          className="search-row"
          onSubmit={(event) => {
            event.preventDefault();
            const form = event.currentTarget;
            const data = new FormData(form);
            save.mutate(
              { email: String(data.get("email")), role: String(data.get("role")) },
              { onSuccess: () => form.reset() },
            );
          }}
        >
          <input
            name="email"
            type="email"
            required
            aria-label="E-mail of the new member"
            placeholder="E-mail of a registered user"
          />
          <select name="role" aria-label="Role">
            <option value="viewer">Viewer: read and ask</option>
            <option value="editor">Editor: also manage documents</option>
          </select>
          <button disabled={save.isPending}>Add member</button>
        </form>
      )}
    </section>
  );
}

function DangerZone({ kb }: { kb: KnowledgeBase }) {
  const queries = useQueryClient();
  const navigate = useNavigate();
  const remove = useMutation({
    mutationFn: () => api.delete(`/knowledge-bases/${kb.id}`),
    onSuccess: async () => {
      await navigate("/");
      await queries.invalidateQueries({ queryKey: ["knowledge-bases"] });
    },
  });
  return (
    <section className="panel">
      <h2>Delete knowledge base</h2>
      <p>This deletes all documents and conversations in it. It cannot be undone.</p>
      <ErrorNote error={remove.error} />
      <button
        className="danger"
        disabled={remove.isPending}
        onClick={() => {
          if (prompt(`Type the name "${kb.name}" to delete it.`) === kb.name) remove.mutate();
        }}
      >
        Delete knowledge base
      </button>
    </section>
  );
}
