"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import SafeMarkdown from "@/components/markdown/SafeMarkdown";
import { apiRequest } from "@/shared/api/client";
import type { LabAttempt, LabSubmissionResult } from "@/modules/practice/contracts";

export default function PracticeLabWorkspace({
  slug,
  attemptId,
}: {
  slug: string;
  attemptId: string;
}) {
  const [attempt, setAttempt] = useState<LabAttempt | null>(null);
  const [answers, setAnswers] = useState<Record<string, string>>({});
  const [results, setResults] = useState<Record<string, LabSubmissionResult>>({});
  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState<string | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    if (!attemptId) return () => { active = false; };
    apiRequest<LabAttempt>(`/labs/attempts/${encodeURIComponent(attemptId)}`)
      .then((result) => {
        if (active) setAttempt(result);
      })
      .catch((reason: unknown) => {
        if (active) setError(reason instanceof Error ? reason.message : "Could not load this lab attempt.");
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [attemptId]);
  const missingAttempt = !attemptId;
  const isLoading = !missingAttempt && loading;
  const visibleError = error || (missingAttempt
    ? "This workspace needs a valid attempt. Start or resume the lab from its details page."
    : "");

  async function submit(checkpointId: string) {
    if (!attempt || !attemptId) return;
    setSubmitting(checkpointId);
    setError("");
    try {
      const result = await apiRequest<LabSubmissionResult>(
        `/labs/attempts/${encodeURIComponent(attemptId)}/submissions`,
        {
          method: "POST",
          body: JSON.stringify({ checkpoint_id: checkpointId, answer: answers[checkpointId] ?? "" }),
        },
      );
      setResults((current) => ({ ...current, [checkpointId]: result }));
      setAttempt(await apiRequest<LabAttempt>(`/labs/attempts/${encodeURIComponent(attemptId)}`));
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not submit this checkpoint.");
    } finally {
      setSubmitting(null);
    }
  }

  return (
    <main className="account-page practice-page">
      <div className="account-container">
        <nav className="practice-breadcrumb" aria-label="Breadcrumb">
          <Link href="/practice">Practice Labs</Link><span aria-hidden="true">/</span>
          <Link href={`/practice/${encodeURIComponent(slug)}`}>{attempt?.lab.title ?? "Lab"}</Link>
          <span aria-hidden="true">/</span><span>Workspace</span>
        </nav>
        {isLoading ? <p className="auth-loading" role="status">Loading lab workspace…</p> : null}
        {visibleError ? <p className="auth-alert auth-alert-error" role="alert">{visibleError}</p> : null}
        {attempt ? (
          <>
            <header className="practice-detail-header">
              <div>
                <p className="eyebrow">Version {attempt.lab.version_number} · {attempt.lab.difficulty}</p>
                <h1>{attempt.lab.title}</h1>
                <p className="account-muted">Follow the instructions, then submit each checkpoint for server-side validation.</p>
              </div>
              <Link className="button button-secondary" href="/practice/my-progress">My progress</Link>
            </header>
            {attempt.status === "completed" ? (
              <p className="practice-complete-banner" role="status">Lab completed. Your completion is recorded for version {attempt.lab.version_number}.</p>
            ) : null}
            <section className="account-panel practice-progress-panel" aria-label="Lab progress">
              <div>
                <strong>{attempt.progress.completed_required_checkpoints} / {attempt.progress.required_checkpoints}</strong>
                <span> required checkpoints complete</span>
              </div>
              <progress
                max={Math.max(attempt.progress.required_checkpoints, 1)}
                value={attempt.progress.completed_required_checkpoints}
                aria-label="Required checkpoint progress"
              />
            </section>
            <section className="account-panel">
              <h2>Instructions</h2>
              <SafeMarkdown className="practice-markdown" source={attempt.lab.instructions_markdown} />
            </section>
            <section className="practice-checkpoints" aria-label="Lab checkpoints">
              {attempt.lab.checkpoints.map((checkpoint) => {
                const result = results[checkpoint.id];
                return (
                  <article className="account-panel practice-checkpoint" key={checkpoint.id}>
                    <div className="practice-checkpoint-heading">
                      <div>
                        <p className="eyebrow">Checkpoint {checkpoint.position}{checkpoint.is_required ? " · Required" : " · Optional"}</p>
                        <h2>{checkpoint.title}</h2>
                      </div>
                      {checkpoint.solved ? <span className="practice-complete">Complete</span> : null}
                    </div>
                    <SafeMarkdown className="practice-markdown" source={checkpoint.prompt} />
                    {!checkpoint.solved && attempt.status === "in_progress" ? (
                      <form onSubmit={(event) => { event.preventDefault(); void submit(checkpoint.id); }}>
                        <label className="practice-answer-field">
                          <span>Your answer</span>
                          <input
                            value={answers[checkpoint.id] ?? ""}
                            onChange={(event) => setAnswers((current) => ({ ...current, [checkpoint.id]: event.target.value }))}
                            autoComplete="off"
                            maxLength={1000}
                            required
                          />
                        </label>
                        <button className="button button-primary" disabled={submitting !== null} type="submit">
                          {submitting === checkpoint.id ? "Checking…" : "Submit checkpoint"}
                        </button>
                      </form>
                    ) : null}
                    {result ? (
                      <p className={result.correct ? "practice-feedback practice-feedback-success" : "practice-feedback"} role="status">
                        {result.message}
                      </p>
                    ) : null}
                  </article>
                );
              })}
            </section>
            <footer className="practice-workspace-footer">
              <Link href={`/practice/${encodeURIComponent(slug)}`}>Back to lab details</Link>
              {attempt.status === "completed" ? <Link className="button button-primary" href="/practice/my-progress">View completion</Link> : null}
            </footer>
          </>
        ) : null}
      </div>
    </main>
  );
}
