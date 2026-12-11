import { useEffect, useId, useRef, type ReactNode } from "react";

export function ErrorNote({ error }: { error: unknown }) {
  if (!error) return null;
  return (
    <p className="note error" role="alert">
      {error instanceof Error ? error.message : String(error)}
    </p>
  );
}

export function PageHeader({
  title,
  intro,
  actions,
}: {
  title: string;
  intro?: ReactNode;
  actions?: ReactNode;
}) {
  return (
    <header className="page-header">
      <div>
        <h1>{title}</h1>
        {intro && <p className="muted">{intro}</p>}
      </div>
      {actions && <div className="actions">{actions}</div>}
    </header>
  );
}

export function Field({
  label,
  hint,
  children,
}: {
  label: string;
  hint?: ReactNode;
  children: ReactNode;
}) {
  return (
    <label className="field">
      <span>{label}</span>
      {children}
      {hint && <small className="muted">{hint}</small>}
    </label>
  );
}

/** Native modal dialog: focus trapping, Escape and the backdrop come from the browser. */
export function Dialog({
  title,
  onClose,
  children,
}: {
  title: string;
  onClose: () => void;
  children: ReactNode;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const titleId = useId();
  useEffect(() => {
    const dialog = ref.current;
    if (dialog && !dialog.open) dialog.showModal();
    return () => dialog?.close();
  }, []);
  return (
    <dialog
      ref={ref}
      aria-labelledby={titleId}
      onCancel={(event) => {
        event.preventDefault();
        onClose();
      }}
      onClick={(event) => {
        if (event.target === ref.current) onClose();
      }}
    >
      <div className="dialog-body">
        <header>
          <h2 id={titleId}>{title}</h2>
          <button type="button" className="link" onClick={onClose}>
            Close
          </button>
        </header>
        {children}
      </div>
    </dialog>
  );
}

const STATUS = {
  pending: ["Waiting", "neutral"],
  processing: ["Processing", "busy"],
  running: ["Running", "busy"],
  ready: ["Ready", "good"],
  completed: ["Completed", "good"],
  failed: ["Failed", "bad"],
} as const;

export function Status({ value }: { value: keyof typeof STATUS }) {
  const [label, tone] = STATUS[value];
  return <span className={`status ${tone}`}>{label}</span>;
}
