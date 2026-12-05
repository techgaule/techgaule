"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { apiRequest } from "@/shared/api/client";
import type { LabProgress } from "@/modules/practice/contracts";

export default function PracticeMyProgress() {
  const [progress, setProgress] = useState<LabProgress | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    apiRequest<LabProgress>("/labs/my-progress")
      .then((result) => {
        if (active) setProgress(result);
      })
      .catch((reason: unknown) => {
        if (active) setError(reason instanceof Error ? reason.message : "Could not load your lab progress.");
      });
    return () => {
      active = false;
    };
  }, []);

  return (
    <main className="account-page practice-page">
      <div className="account-container">
        <nav className="practice-breadcrumb" aria-label="Breadcrumb">
          <Link href="/practice">Practice Labs</Link><span aria-hidden="true">/</span><span>My progress</span>
        </nav>
        <header className="account-header">
          <div><p className="eyebrow">Your learning activity</p><h1>My Lab Progress</h1></div>
          <Link className="button button-secondary" href="/practice">Browse labs</Link>
        </header>
        {error ? <p className="auth-alert auth-alert-error" role="alert">{error}</p> : null}
        {!progress && !error ? <p className="auth-loading" role="status">Loading your progress…</p> : null}
        {progress ? (
          <>
            <section className="practice-progress-stats" aria-label="Practice Lab statistics">
              <article className="account-panel"><span>Completed labs</span><strong>{progress.summary.completed}</strong></article>
              <article className="account-panel"><span>In progress</span><strong>{progress.summary.in_progress}</strong></article>
              <article className="account-panel"><span>Attempts started</span><strong>{progress.summary.started}</strong></article>
            </section>
            <section className="account-panel">
              <h2>Continue a lab</h2>
              {progress.in_progress.length ? (
                <div className="practice-progress-list">
                  {progress.in_progress.map((item) => (
                    <article key={item.attempt_id}>
                      <div><h3>{item.title}</h3><p>Version {item.version_number} · {item.completed_checkpoints} of {item.total_checkpoints} checkpoints</p></div>
                      <Link className="button button-primary" href={`/practice/${encodeURIComponent(item.slug)}/work?attempt_id=${encodeURIComponent(item.attempt_id)}`}>Resume</Link>
                    </article>
                  ))}
                </div>
              ) : <p className="account-muted">You have no labs in progress.</p>}
            </section>
            <section className="account-panel">
              <h2>Completed labs</h2>
              {progress.completed.length ? (
                <div className="practice-progress-list">
                  {progress.completed.map((item) => (
                    <article key={`${item.slug}-${item.version_number}-${item.completed_at}`}>
                      <div><h3>{item.title}</h3><p>Version {item.version_number} · Completed {new Date(item.completed_at).toLocaleDateString()}</p></div>
                      <Link href={`/practice/${encodeURIComponent(item.slug)}`}>View lab</Link>
                    </article>
                  ))}
                </div>
              ) : <p className="account-muted">Completed labs will appear here.</p>}
            </section>
          </>
        ) : null}
      </div>
    </main>
  );
}
