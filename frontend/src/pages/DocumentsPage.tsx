import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useRef, useState } from "react";

import { api } from "../api/client";
import type { Chunk, NexusDocument, Page, System } from "../api/types";
import { useAuth } from "../auth";
import { InjectionNote } from "../components/SourcePreview";
import { Dialog, ErrorNote, Status } from "../components/ui";
import { formatBytes, formatCount, formatDate, formatNumber } from "../format";
import { useKnowledgeBase } from "./KnowledgeBaseLayout";

const PAGE_SIZE = 50;
const isActive = (document: NexusDocument) =>
  document.status === "pending" || document.status === "processing";

export function DocumentsPage() {
  const kb = useKnowledgeBase();
  const queries = useQueryClient();
  const [offset, setOffset] = useState(0);
  const [restricted, setRestricted] = useState(false);
  const [dragging, setDragging] = useState(false);
  const [notes, setNotes] = useState<string[]>([]);
  const [viewing, setViewing] = useState<NexusDocument | null>(null);
  const picker = useRef<HTMLInputElement>(null);
  const canEdit = kb.role !== "viewer";

  const system = useQuery({ queryKey: ["system"], queryFn: () => api.get<System>("/system") });
  const documents = useQuery({
    queryKey: ["documents", kb.id, offset],
    queryFn: () =>
      api.get<Page<NexusDocument>>(
        `/knowledge-bases/${kb.id}/documents?limit=${PAGE_SIZE}&offset=${offset}`,
      ),
    refetchInterval: (query) => (query.state.data?.items.some(isActive) ? 1500 : false),
  });
  const refresh = () =>
    Promise.all(
      ["documents", "knowledge-base", "knowledge-bases"].map((key) =>
        queries.invalidateQueries({ queryKey: [key] }),
      ),
    );

  const upload = useMutation({
    mutationFn: async (files: File[]) => {
      const results: string[] = [];
      // One after the other: the server limits uploads per minute.
      for (const file of files) {
        const form = new FormData();
        form.append("file", file);
        form.append("restricted", String(restricted));
        try {
          const path = `/knowledge-bases/${kb.id}/documents`;
          const { duplicate } = await api.upload<{ duplicate: boolean }>("POST", path, form);
          if (duplicate) results.push(`${file.name}: identical content already exists, skipped.`);
        } catch (error) {
          results.push(`${file.name}: ${error instanceof Error ? error.message : "failed"}`);
        }
        await refresh();
      }
      return results;
    },
    onMutate: () => setNotes([]),
    onSuccess: setNotes,
  });

  const total = documents.data?.total ?? 0;
  return (
    <>
      {canEdit && (
        <section
          className={`dropzone${dragging ? " dragging" : ""}`}
          aria-label="Upload documents"
          onDragOver={(event) => {
            event.preventDefault();
            setDragging(true);
          }}
          onDragLeave={() => setDragging(false)}
          onDrop={(event) => {
            event.preventDefault();
            setDragging(false);
            if (event.dataTransfer.files.length) upload.mutate([...event.dataTransfer.files]);
          }}
        >
          <div>
            <strong>Drop files here</strong>
            {system.data && (
              <div className="muted">
                {system.data.accepted_extensions.join(", ")}, up to{" "}
                {formatBytes(system.data.max_upload_bytes)} each
              </div>
            )}
          </div>
          <label className="check">
            <input
              type="checkbox"
              checked={restricted}
              onChange={(event) => setRestricted(event.target.checked)}
            />
            Restricted: only I and the owner can see them
          </label>
          <input
            ref={picker}
            type="file"
            multiple
            hidden
            aria-label="Choose files"
            accept={system.data?.accepted_extensions.join(",")}
            onChange={(event) => {
              if (event.target.files?.length) upload.mutate([...event.target.files]);
              event.target.value = "";
            }}
          />
          <button
            className="primary"
            disabled={upload.isPending}
            onClick={() => picker.current?.click()}
          >
            {upload.isPending ? "Uploading…" : "Choose files"}
          </button>
        </section>
      )}
      {notes.length > 0 && (
        <ul className="note warning" role="status">
          {notes.map((note) => (
            <li key={note}>{note}</li>
          ))}
        </ul>
      )}
      <ErrorNote error={documents.error} />
      {documents.data && total === 0 && (
        <p className="empty">
          {canEdit
            ? "No documents yet. Add some files to start asking questions."
            : "No documents are available to you in this knowledge base."}
        </p>
      )}
      {total > 0 && (
        <div className="table-scroll with-menus">
          <table>
            <thead>
              <tr>
                <th>Document</th>
                <th>Status</th>
                <th className="number">Passages</th>
                <th className="number">Size</th>
                <th>Changed</th>
                <th>
                  <span className="visually-hidden">Actions</span>
                </th>
              </tr>
            </thead>
            <tbody>
              {documents.data?.items.map((document) => (
                <DocumentRow
                  key={document.id}
                  document={document}
                  canEdit={canEdit}
                  isOwner={kb.role === "owner"}
                  onView={() => setViewing(document)}
                  onChanged={refresh}
                />
              ))}
            </tbody>
          </table>
        </div>
      )}
      {total > PAGE_SIZE && (
        <div className="pager">
          <button disabled={offset === 0} onClick={() => setOffset(offset - PAGE_SIZE)}>
            Previous
          </button>
          <span>
            {offset + 1}–{Math.min(offset + PAGE_SIZE, total)} of {total}
          </span>
          <button
            disabled={offset + PAGE_SIZE >= total}
            onClick={() => setOffset(offset + PAGE_SIZE)}
          >
            Next
          </button>
        </div>
      )}
      {viewing && <PassagesDialog document={viewing} onClose={() => setViewing(null)} />}
    </>
  );
}

function DocumentRow({
  document,
  canEdit,
  isOwner,
  onView,
  onChanged,
}: {
  document: NexusDocument;
  canEdit: boolean;
  isOwner: boolean;
  onView: () => void;
  onChanged: () => Promise<unknown>;
}) {
  const { user } = useAuth();
  const picker = useRef<HTMLInputElement>(null);
  const url = `/documents/${document.id}`;
  const action = useMutation({
    mutationFn: (run: () => Promise<unknown>) => run(),
    onSettled: onChanged,
  });
  const stale = document.indexed_version !== null && document.indexed_version !== document.version;
  return (
    <tr>
      <td>
        <button className="link" onClick={onView} disabled={document.chunk_count === 0}>
          {document.filename}
        </button>
        <div className="muted">
          {document.version > 1 && <>Version {document.version} </>}
          {document.page_count && <>{document.page_count} pages </>}
          {document.restricted && <span className="tag">Restricted</span>}
        </div>
      </td>
      <td>
        <Status value={document.status} />
        {document.error && <div className="error-text">{document.error}</div>}
        {stale && <div className="muted">Version {document.indexed_version} is searchable</div>}
        <ErrorNote error={action.error} />
      </td>
      <td className="number">{formatNumber(document.chunk_count)}</td>
      <td className="number">{formatBytes(document.size_bytes)}</td>
      <td>{formatDate(document.updated_at)}</td>
      <td className="row-actions">
        <details>
          <summary aria-label={`Actions for ${document.filename}`}>Actions</summary>
          <div
            className="menu"
            onClick={(event) => event.currentTarget.closest("details")?.removeAttribute("open")}
          >
            <button
              onClick={() =>
                action.mutate(() => api.download(`${url}/download`, document.filename))
              }
            >
              Download
            </button>
            {canEdit && (
              <>
                <button onClick={() => picker.current?.click()}>Upload new version</button>
                <button onClick={() => action.mutate(() => api.post(`${url}/reprocess`))}>
                  Process again
                </button>
                {(isOwner || document.uploader_id === user?.id) && (
                  <button
                    onClick={() =>
                      action.mutate(() => api.patch(url, { restricted: !document.restricted }))
                    }
                  >
                    {document.restricted ? "Share with members" : "Restrict access"}
                  </button>
                )}
                <button
                  className="danger"
                  onClick={() => {
                    if (confirm(`Delete "${document.filename}"? This cannot be undone.`))
                      action.mutate(() => api.delete(url));
                  }}
                >
                  Delete
                </button>
              </>
            )}
          </div>
        </details>
        <input
          ref={picker}
          type="file"
          hidden
          aria-label={`New version of ${document.filename}`}
          onChange={(event) => {
            const file = event.target.files?.[0];
            event.target.value = "";
            if (!file) return;
            const form = new FormData();
            form.append("file", file);
            action.mutate(() => api.upload("PUT", `${url}/content`, form));
          }}
        />
      </td>
    </tr>
  );
}

function PassagesDialog({ document, onClose }: { document: NexusDocument; onClose: () => void }) {
  const [limit, setLimit] = useState(20);
  const chunks = useQuery({
    queryKey: ["chunks", document.id, document.indexed_version, limit],
    queryFn: () => api.get<Page<Chunk>>(`/documents/${document.id}/chunks?limit=${limit}`),
    placeholderData: (previous) => previous,
  });
  return (
    <Dialog title={document.filename} onClose={onClose}>
      <p className="muted">
        {formatCount(document.chunk_count, "passage")}, about{" "}
        {formatCount(document.token_count, "token")}. This is how the document was split for
        searching.
      </p>
      <ErrorNote error={chunks.error} />
      <ol className="passages">
        {chunks.data?.items.map((chunk) => (
          <li key={chunk.id}>
            <div className="muted">
              {[chunk.section, chunk.page_start && `page ${chunk.page_start}`]
                .filter(Boolean)
                .join(" · ")}{" "}
              ({chunk.token_count} tokens)
            </div>
            <InjectionNote flags={chunk.injection_flags} />
            <p>{chunk.text}</p>
          </li>
        ))}
      </ol>
      {chunks.data && chunks.data.total > limit && limit < 200 && (
        <button onClick={() => setLimit(Math.min(limit + 60, 200))}>Show more</button>
      )}
    </Dialog>
  );
}
