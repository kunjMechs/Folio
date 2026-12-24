import { useState } from "react";

export function Login({ done }: { done: () => void }) {
  const [error, setError] = useState(""),
    [busy, setBusy] = useState(false);
  async function submit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = e.currentTarget;
    const body = JSON.stringify(Object.fromEntries(new FormData(form)));
    setBusy(true);
    setError("");
    try {
      const r = await fetch("/api/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body,
      });
      if (r.ok) return done();
      const reply = await r.json().catch(() => ({}));
      setError(
        typeof reply.detail === "string"
          ? reply.detail
          : "Sign in failed. Try again.",
      );
      form.querySelector<HTMLInputElement>("[name=password]")?.select();
    } catch {
      setError("Cannot reach the server. Check your connection and try again.");
    } finally {
      setBusy(false);
    }
  }
  return (
    <main className="login">
      <form onSubmit={submit}>
        <h1>Sign in to Folio</h1>
        <label>
          Email
          <input
            className="field"
            type="email"
            name="email"
            autoComplete="username"
            required
            autoFocus
          />
        </label>
        <label>
          Password
          <input
            className="field"
            type="password"
            name="password"
            autoComplete="current-password"
            required
          />
        </label>
        {error && (
          <p className="err" role="alert">
            {error}
          </p>
        )}
        <button className="btn primary" disabled={busy}>
          {busy ? "Signing in…" : "Sign in"}
        </button>
      </form>
    </main>
  );
}
