import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { api } from "../api/client";
import type { ModelConfig, Provider } from "../api/types";
import { Dialog, ErrorNote, Field, PageHeader } from "../components/ui";
import { formatMs } from "../format";

const PROVIDERS: Record<Provider, { label: string; model: string; url: string }> = {
  ollama: { label: "Ollama (local)", model: "qwen2.5:1.5b", url: "http://ollama:11434" },
  openai: { label: "OpenAI-compatible", model: "", url: "https://api.openai.com/v1" },
  anthropic: { label: "Anthropic", model: "claude-opus-5-5", url: "https://api.anthropic.com" },
};

export function ModelsPage() {
  const [editing, setEditing] = useState<ModelConfig | "new" | null>(null);
  const configs = useQuery({
    queryKey: ["model-configs"],
    queryFn: () => api.get<ModelConfig[]>("/model-configs"),
  });
  return (
    <>
      <PageHeader
        title="Models"
        intro="Language models that write the answers. They are private to your account, and stored API keys are encrypted and never shown again."
        actions={
          <button className="primary" onClick={() => setEditing("new")}>
            Add model
          </button>
        }
      />
      <ErrorNote error={configs.error} />
      {configs.data?.length === 0 && (
        <p className="empty">
          No models yet. Without one, chat answers by quoting the best matching sentences.
        </p>
      )}
      {configs.data?.map((config) => (
        <ModelRow key={config.id} config={config} onEdit={() => setEditing(config)} />
      ))}
      {editing && (
        <ModelDialog
          config={editing === "new" ? null : editing}
          first={!configs.data?.length}
          onClose={() => setEditing(null)}
        />
      )}
    </>
  );
}

function ModelRow({ config, onEdit }: { config: ModelConfig; onEdit: () => void }) {
  const queries = useQueryClient();
  const test = useMutation({
    mutationFn: () =>
      api.post<{ ok: boolean; message: string; latency_ms: number | null }>(
        `/model-configs/${config.id}/test`,
      ),
  });
  const remove = useMutation({
    mutationFn: () => api.delete(`/model-configs/${config.id}`),
    onSuccess: () => queries.invalidateQueries({ queryKey: ["model-configs"] }),
  });
  return (
    <section className="panel">
      <h2>
        {config.name} {config.is_default && <span className="tag">Default</span>}
      </h2>
      <p className="muted">
        {PROVIDERS[config.provider].label} · {config.model}
        {config.base_url && ` · ${config.base_url}`} ·{" "}
        {config.has_api_key ? "API key stored" : "no API key"}
      </p>
      <div className="actions">
        <button onClick={() => test.mutate()} disabled={test.isPending}>
          {test.isPending ? "Testing…" : "Test connection"}
        </button>
        <button onClick={onEdit}>Edit</button>
        <button
          className="danger"
          onClick={() => confirm(`Delete "${config.name}"?`) && remove.mutate()}
        >
          Delete
        </button>
      </div>
      <ErrorNote error={test.error ?? remove.error} />
      {test.data && (
        <p className={`note ${test.data.ok ? "good" : "error"}`} role="status">
          {test.data.message}
          {test.data.latency_ms !== null && ` (${formatMs(test.data.latency_ms)})`}
        </p>
      )}
    </section>
  );
}

function ModelDialog({
  config,
  first,
  onClose,
}: {
  config: ModelConfig | null;
  first: boolean;
  onClose: () => void;
}) {
  const queries = useQueryClient();
  const [provider, setProvider] = useState<Provider>(config?.provider ?? "ollama");
  const save = useMutation({
    mutationFn: (body: Record<string, unknown>) =>
      config
        ? api.put<ModelConfig>(`/model-configs/${config.id}`, body)
        : api.post<ModelConfig>("/model-configs", body),
    onSuccess: async () => {
      await queries.invalidateQueries({ queryKey: ["model-configs"] });
      onClose();
    },
  });
  const defaults = PROVIDERS[provider];
  return (
    <Dialog title={config ? "Edit model" : "Add model"} onClose={onClose}>
      <form
        onSubmit={(event) => {
          event.preventDefault();
          const form = new FormData(event.currentTarget);
          const text = (name: string) => String(form.get(name) ?? "").trim() || null;
          const number = (name: string) => (text(name) === null ? null : Number(text(name)));
          const key = text("api_key");
          save.mutate({
            name: text("name"),
            provider,
            model: text("model"),
            base_url: text("base_url"),
            temperature: number("temperature"),
            max_output_tokens: number("max_output_tokens"),
            input_price: number("input_price"),
            output_price: number("output_price"),
            is_default: form.get("is_default") === "on",
            ...(key ? { api_key: key } : {}),
          });
        }}
      >
        <Field label="Provider">
          <select
            value={provider}
            onChange={(event) => setProvider(event.target.value as Provider)}
          >
            {Object.entries(PROVIDERS).map(([value, { label }]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
        </Field>
        <Field label="Display name">
          <input name="name" required maxLength={120} defaultValue={config?.name} />
        </Field>
        <Field label="Model identifier">
          <input
            key={provider}
            name="model"
            required
            maxLength={200}
            defaultValue={config?.provider === provider ? config.model : defaults.model}
          />
        </Field>
        <Field
          label="Address"
          hint={provider === "ollama" ? undefined : `Empty uses ${defaults.url}`}
        >
          <input
            key={provider}
            name="base_url"
            type="url"
            required={provider === "ollama"}
            placeholder={defaults.url}
            defaultValue={
              config?.provider === provider
                ? (config.base_url ?? "")
                : provider === "ollama"
                  ? defaults.url
                  : ""
            }
          />
        </Field>
        {provider !== "ollama" && (
          <Field
            label="API key"
            hint={
              config?.has_api_key
                ? "A key is stored. Leave empty to keep it. A changed provider or address needs the key again."
                : undefined
            }
          >
            <input name="api_key" type="password" autoComplete="off" maxLength={1000} />
          </Field>
        )}
        <div className="field-grid">
          <Field label="Longest answer in tokens">
            <input
              name="max_output_tokens"
              type="number"
              required
              min={64}
              max={32000}
              defaultValue={config?.max_output_tokens ?? 1024}
            />
          </Field>
          {provider !== "anthropic" && (
            <Field label="Temperature" hint="Empty uses the model's default">
              <input
                name="temperature"
                type="number"
                min={0}
                max={2}
                step={0.1}
                defaultValue={config?.temperature ?? ""}
              />
            </Field>
          )}
          <Field label="USD per million input tokens" hint="Only for cost estimates">
            <input
              name="input_price"
              type="number"
              min={0}
              step="any"
              defaultValue={config?.input_price ?? ""}
            />
          </Field>
          <Field label="USD per million output tokens">
            <input
              name="output_price"
              type="number"
              min={0}
              step="any"
              defaultValue={config?.output_price ?? ""}
            />
          </Field>
        </div>
        <label className="check">
          <input name="is_default" type="checkbox" defaultChecked={config?.is_default ?? first} />
          Use this model by default
        </label>
        <ErrorNote error={save.error} />
        <button className="primary" disabled={save.isPending}>
          Save model
        </button>
      </form>
    </Dialog>
  );
}
