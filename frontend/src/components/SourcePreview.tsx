import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { api } from "../api/client";
import type { Chunk, ChunkContext } from "../api/types";
import { Dialog, ErrorNote } from "./ui";

export function InjectionNote({ flags }: { flags: string[] }) {
  if (!flags.length) return null;
  return (
    <p className="note warning">
      This passage contains text that looks like instructions to an AI model ({flags.join(", ")}).
      It is treated as plain content.
    </p>
  );
}

/** Shows a cited passage between its neighbours, as it currently is in the document. */
export function SourcePreview({ chunkId, onClose }: { chunkId: string; onClose: () => void }) {
  const [error, setError] = useState<unknown>(null);
  const preview = useQuery({
    queryKey: ["chunk", chunkId],
    queryFn: () => api.get<ChunkContext>(`/chunks/${chunkId}`),
  });
  const data = preview.data;
  return (
    <Dialog title={data?.filename ?? "Source"} onClose={onClose}>
      {preview.isPending && <p className="muted">Loading…</p>}
      {preview.error && (
        <p className="note error" role="alert">
          The passage is not available. The document may have been changed or deleted since the
          answer was written.
        </p>
      )}
      {data && (
        <>
          <p className="muted">
            {[location(data.chunk), data.chunk.section].filter(Boolean).join(" · ")}
          </p>
          <InjectionNote flags={data.chunk.injection_flags} />
          <div className="passage">
            {data.before && <p className="muted">{data.before.text}</p>}
            <p>
              <mark>{data.chunk.text}</mark>
            </p>
            {data.after && <p className="muted">{data.after.text}</p>}
          </div>
          <ErrorNote error={error} />
          <button
            onClick={() => {
              const id = data.chunk.document_id;
              api.download(`/documents/${id}/download`, data.filename).catch(setError);
            }}
          >
            Download document
          </button>
        </>
      )}
    </Dialog>
  );
}

function location(chunk: Chunk): string | null {
  const range = (label: string, start: number, end: number | null) =>
    end && end !== start ? `${label}s ${start}–${end}` : `${label} ${start}`;
  if (chunk.page_start) return range("Page", chunk.page_start, chunk.page_end);
  if (chunk.row_start) return range("Row", chunk.row_start, chunk.row_end);
  return null;
}
