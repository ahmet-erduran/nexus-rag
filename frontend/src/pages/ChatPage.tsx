import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";

import { api, ApiError } from "../api/client";
import type {
  AnswerMetrics,
  Conversation,
  ConversationDetail,
  ModelConfig,
  Source,
} from "../api/types";
import { AnswerText } from "../components/AnswerText";
import { InjectionNote, SourcePreview } from "../components/SourcePreview";
import { ErrorNote } from "../components/ui";
import { formatCost, formatCount, formatMs, formatNumber } from "../format";
import { useKnowledgeBase } from "./KnowledgeBaseLayout";

interface LiveTurn {
  question: string;
  text: string;
  sources: Source[];
  searched: boolean;
}

const conversationQuery = (id: string) => ({
  queryKey: ["conversation", id],
  queryFn: () => api.get<ConversationDetail>(`/conversations/${id}`),
});

export function ChatPage() {
  const kb = useKnowledgeBase();
  const { conversationId } = useParams();
  const navigate = useNavigate();
  const queries = useQueryClient();
  const [draft, setDraft] = useState("");
  const [modelId, setModelId] = useState("");
  const [live, setLive] = useState<LiveTurn | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [preview, setPreview] = useState<string | null>(null);
  const controller = useRef<AbortController | null>(null);
  const end = useRef<HTMLDivElement>(null);

  const conversations = useQuery({
    queryKey: ["conversations", kb.id],
    queryFn: () => api.get<Conversation[]>(`/knowledge-bases/${kb.id}/conversations`),
  });
  const conversation = useQuery({
    ...conversationQuery(conversationId ?? ""),
    enabled: !!conversationId,
  });
  const models = useQuery({
    queryKey: ["model-configs"],
    queryFn: () => api.get<ModelConfig[]>("/model-configs"),
  });

  // Leaving a conversation stops its stream, so tokens never land in another one.
  useEffect(
    () => () => {
      controller.current?.abort();
      controller.current = null;
      setLive(null);
      setError(null);
    },
    [conversationId],
  );
  const messageCount = conversation.data?.messages.length ?? 0;
  useEffect(() => {
    end.current?.scrollIntoView?.({ block: "end" });
  }, [messageCount, live?.text]);

  const remove = useMutation({
    mutationFn: (id: string) => api.delete(`/conversations/${id}`),
    onSuccess: async (_, id) => {
      if (id === conversationId) await navigate(`/kb/${kb.id}/chat`);
      await queries.invalidateQueries({ queryKey: ["conversations", kb.id] });
    },
  });

  async function ask() {
    const question = draft.trim();
    if (!question || live) return;
    const abort = new AbortController();
    controller.current = abort;
    setDraft("");
    setError(null);
    setLive({ question, text: "", sources: [], searched: false });
    try {
      const body = {
        question,
        conversation_id: conversationId ?? null,
        model_config_id: modelId || null,
      };
      let savedAs: string | null = null;
      for await (const item of api.chat(`/knowledge-bases/${kb.id}/chat`, body, abort.signal)) {
        if (item.event === "error") throw new ApiError(0, item.data.code, item.data.message);
        if (item.event === "done") savedAs = item.data.conversation_id;
        if (item.event === "sources")
          setLive((turn) => turn && { ...turn, sources: item.data.sources, searched: true });
        if (item.event === "token")
          setLive((turn) => turn && { ...turn, text: turn.text + item.data.text });
      }
      if (!savedAs) throw new Error("The connection was lost before the answer was complete.");
      // Load the saved turn before removing the live one, so the page does not jump.
      await queries.fetchQuery({ ...conversationQuery(savedAs), staleTime: 0 });
      void queries.invalidateQueries({ queryKey: ["conversations", kb.id] });
      if (controller.current !== abort) return;
      setLive(null);
      if (savedAs !== conversationId) await navigate(`/kb/${kb.id}/chat/${savedAs}`);
    } catch (failure) {
      if (controller.current !== abort) return;
      setLive(null);
      // An unfinished turn is not saved, so give the question back.
      setDraft((current) => current || question);
      if (!abort.signal.aborted) setError(failure);
    }
  }

  const openSource = (source: Source) => setPreview(source.chunk_id);
  return (
    <div className="chat">
      <aside aria-label="Conversations">
        <Link className="button" to={`/kb/${kb.id}/chat`}>
          New conversation
        </Link>
        <ul>
          {conversations.data?.map((item) => (
            <li key={item.id} className={item.id === conversationId ? "current" : undefined}>
              <Link to={`/kb/${kb.id}/chat/${item.id}`}>{item.title}</Link>
              <button
                className="link"
                aria-label={`Delete conversation ${item.title}`}
                onClick={() => confirm("Delete this conversation?") && remove.mutate(item.id)}
              >
                ×
              </button>
            </li>
          ))}
        </ul>
        <ErrorNote error={remove.error} />
      </aside>
      <section className="conversation">
        <div className="messages">
          <ErrorNote error={conversation.error} />
          {!conversationId && !live && (
            <div className="empty">
              {kb.document_count === 0 ? (
                <>
                  This knowledge base is empty.{" "}
                  <Link to={`/kb/${kb.id}/documents`}>Add documents</Link> to ask questions about
                  them.
                </>
              ) : (
                "Ask a question. The answer will cite the passages it is based on."
              )}
            </div>
          )}
          {conversation.data?.messages.map((message) =>
            message.role === "user" ? (
              <p key={message.id} className="question">
                {message.content}
              </p>
            ) : (
              <article key={message.id} className={message.refused ? "answer refused" : "answer"}>
                <AnswerText
                  text={message.content}
                  sources={message.citations}
                  onCite={openSource}
                />
                <SourceList sources={message.citations} onOpen={openSource} />
                {!message.refused && message.citations.length === 0 && (
                  <p className="note warning">
                    This answer names no source. Do not rely on it without checking the documents.
                  </p>
                )}
                <Metrics metrics={message.metrics} />
              </article>
            ),
          )}
          {live && (
            <>
              <p className="question">{live.question}</p>
              <article className="answer" aria-busy="true">
                {live.text ? (
                  <AnswerText text={live.text} sources={live.sources} onCite={openSource} />
                ) : (
                  <p className="muted">
                    {live.searched
                      ? `Found ${formatCount(live.sources.length, "passage")}. Writing the answer…`
                      : "Searching the documents…"}
                  </p>
                )}
              </article>
            </>
          )}
          <ErrorNote error={error} />
          <div ref={end} />
        </div>
        <form
          className="composer"
          onSubmit={(event) => {
            event.preventDefault();
            void ask();
          }}
        >
          <textarea
            aria-label="Question"
            placeholder="Ask about your documents"
            rows={2}
            maxLength={2000}
            value={draft}
            onChange={(event) => setDraft(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
                event.preventDefault();
                void ask();
              }
            }}
          />
          <div className="composer-bar">
            <select
              aria-label="Model"
              value={modelId}
              onChange={(event) => setModelId(event.target.value)}
            >
              <option value="">
                {defaultLabel(models.data?.find((model) => model.is_default))}
              </option>
              {models.data
                ?.filter((model) => !model.is_default)
                .map((model) => (
                  <option key={model.id} value={model.id}>
                    {model.name}
                  </option>
                ))}
            </select>
            {models.data?.length === 0 && (
              <Link to="/models" className="muted">
                Add a language model for written answers
              </Link>
            )}
            {live ? (
              <button type="button" onClick={() => controller.current?.abort()}>
                Stop
              </button>
            ) : (
              <button className="primary" disabled={!draft.trim()}>
                Ask
              </button>
            )}
          </div>
        </form>
      </section>
      {preview && <SourcePreview chunkId={preview} onClose={() => setPreview(null)} />}
    </div>
  );
}

const defaultLabel = (model: ModelConfig | undefined) =>
  model ? model.name : "Quotes only (no language model)";

function SourceList({ sources, onOpen }: { sources: Source[]; onOpen: (source: Source) => void }) {
  if (!sources.length) return null;
  return (
    <ol className="sources" aria-label="Sources">
      {sources.map((source) => (
        <li key={source.number}>
          <button onClick={() => onOpen(source)}>
            <span className="cite">{source.number}</span>
            <span>
              <strong>{source.filename}</strong>{" "}
              <span className="muted">
                {[source.location, source.section].filter(Boolean).join(" · ")}
              </span>
              <span className="snippet">{source.snippet}</span>
            </span>
          </button>
          <InjectionNote flags={source.injection_flags} />
        </li>
      ))}
    </ol>
  );
}

function Metrics({ metrics }: { metrics: Partial<AnswerMetrics> }) {
  if (!metrics.model) return null;
  const tokens = `${formatNumber(metrics.input_tokens ?? 0)} tokens in, ${formatNumber(metrics.output_tokens ?? 0)} out`;
  return (
    <details className="metrics">
      <summary>
        {metrics.model}, {formatMs((metrics.retrieval_ms ?? 0) + (metrics.generation_ms ?? 0))}
      </summary>
      <dl>
        <dt>Searched for</dt>
        <dd>{metrics.search_query}</dd>
        <dt>Retrieval</dt>
        <dd>{formatMs(metrics.retrieval_ms ?? 0)}</dd>
        <dt>Generation</dt>
        <dd>{formatMs(metrics.generation_ms ?? 0)}</dd>
        <dt>Usage</dt>
        <dd>
          {tokens}
          {!metrics.tokens_reported && " (estimated)"}
        </dd>
        <dt>Estimated cost</dt>
        <dd>{formatCost(metrics.cost_usd)}</dd>
        {!!metrics.uncited_claims && (
          <>
            <dt>Sentences without a source</dt>
            <dd>{metrics.uncited_claims}</dd>
          </>
        )}
      </dl>
    </details>
  );
}
