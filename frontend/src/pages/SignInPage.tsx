import { useState, type FormEvent } from "react";

import { useAuth } from "../auth";
import { ErrorNote, Field } from "../components/ui";

export function SignInPage() {
  const { signIn, register } = useAuth();
  const [registering, setRegistering] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const value = (name: string) => String(form.get(name) ?? "");
    setBusy(true);
    setError(null);
    try {
      if (registering) await register(value("name"), value("email"), value("password"));
      else await signIn(value("email"), value("password"));
    } catch (failure) {
      setError(failure);
      setBusy(false);
    }
  }

  return (
    <main className="sign-in">
      <div>
        <p className="brand">
          Nexus <mark>RAG</mark>
        </p>
        <h1>
          Ask your documents. <mark>Check every answer.</mark>
        </h1>
        <p className="muted">
          Answers come from your own files and link to the passage they rely on.
        </p>
      </div>
      <form onSubmit={(event) => void submit(event)}>
        <h2>{registering ? "Create account" : "Sign in"}</h2>
        {registering && (
          <Field label="Name">
            <input name="name" required maxLength={120} autoComplete="name" />
          </Field>
        )}
        <Field label="E-mail">
          <input name="email" type="email" required autoComplete="email" />
        </Field>
        <Field label="Password" hint={registering ? "At least 10 characters." : undefined}>
          <input
            name="password"
            type="password"
            required
            minLength={registering ? 10 : undefined}
            autoComplete={registering ? "new-password" : "current-password"}
          />
        </Field>
        <ErrorNote error={error} />
        <button className="primary" disabled={busy}>
          {registering ? "Create account" : "Sign in"}
        </button>
        <button
          type="button"
          className="link"
          onClick={() => {
            setRegistering(!registering);
            setError(null);
          }}
        >
          {registering ? "I already have an account" : "Create an account"}
        </button>
      </form>
    </main>
  );
}
