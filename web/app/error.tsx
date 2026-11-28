"use client";

export default function Error({ error }: { error: Error & { digest?: string } }) {
  return (
    <main className="page container">
      <div className="form-error">
        <strong>Client error:</strong> {error.message}
        {error.digest ? ` (digest: ${error.digest})` : ""}
      </div>
      <p className="hint">This boundary exists so the actual client-side error is visible on the page.</p>
    </main>
  );
}
