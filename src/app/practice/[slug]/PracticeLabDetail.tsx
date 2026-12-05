"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import SafeMarkdown from "@/components/markdown/SafeMarkdown";
import { ApiError, apiRequest } from "@/shared/api/client";
import type { LabDetails } from "@/modules/practice/contracts";

export default function PracticeLabDetail({ slug }: { slug: string }) {
  const router = useRouter();
  const [lab, setLab] = useState<LabDetails | null>(null);
  const [loading, setLoading] = useState(true);
  const [starting, setStarting] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    apiRequest<LabDetails>(`/labs/${encodeURIComponent(slug)}`)
      .then((result) => {
        if (active) setLab(result);
      })
      .catch((reason: unknown) => {
        if (active) setError(reason instanceof Error ? reason.message : "Could not load this lab.");
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [slug]);

  async function startLab() {
    setStarting(true);
    setError("");
    try {
      const result = await apiRequest<{ attempt_id: string }>("/labs/" + encodeURIComponent(slug) + "/attempts", {
        method: "POST",
      });
      router.push(`/practice/${encodeURIComponent(slug)}/work?attempt_id=${encodeURIComponent(result.attempt_id)}`);
    } catch (reason) {
      if (reason instanceof ApiError && reason.status === 401) {
        router.replace(`/login?next=${encodeURIComponent(`/practice/${slug}`)}`);
      } else {
        setError(reason instanceof Error ? reason.message : "Could not start this lab.");
      }
    } finally {
      setStarting(false);
    }
  }

  return (
    <main className="account-page practice-page">
      <div className="account-container">
        <nav className="practice-breadcrumb" aria-label="Breadcrumb">
          <Link href="/practice">Practice Labs</Link><span aria-hidden="true">/</span><span>{lab?.title ?? "Lab details"}</span>
        </nav>
        {loading ? <p className="auth-loading" role="status">Loading lab details…</p> : null}
        {error && !lab ? <p className="auth-alert auth-alert-error" role="alert">{error}</p> : null}
        {lab ? (
          <>
            <header className="practice-detail-header">
              <div>
                <p className="eyebrow">{lab.category.name} · {lab.difficulty} · {lab.estimated_minutes} min</p>
                <h1>{lab.title}</h1>
                <p className="account-muted">{lab.summary}</p>
              </div>
              <button className="button button-primary" type="button" disabled={!lab.can_start || starting} onClick={() => void startLab()}>
                {starting ? "Starting…" : lab.has_in_progress_attempt ? "Resume lab" : "Start lab"}
              </button>
            </header>
            {error ? <p className="auth-alert auth-alert-error" role="alert">{error}</p> : null}
            {!lab.can_start ? (
              <section className="account-panel practice-prerequisites" aria-labelledby="prerequisite-title">
                <h2 id="prerequisite-title">Complete prerequisites first</h2>
                <ul>
                  {lab.prerequisites.filter((item) => !item.is_completed).map((item) => (
                    <li key={item.slug}><Link href={`/practice/${encodeURIComponent(item.slug)}`}>{item.title}</Link></li>
                  ))}
                </ul>
              </section>
            ) : null}
            {lab.is_completed ? <p className="practice-complete-banner" role="status">You have completed a published version of this lab.</p> : null}
            <div className="practice-detail-grid">
              <section className="account-panel">
                <h2>About this lab</h2>
                <SafeMarkdown className="practice-markdown" source={lab.description_markdown} />
                <h3>Learning objectives</h3>
                <ul>{lab.learning_objectives.map((objective) => <li key={objective}>{objective}</li>)}</ul>
              </section>
              <aside className="account-panel">
                <h2>Before you begin</h2>
                <p><strong>Estimated time:</strong> {lab.estimated_minutes} minutes</p>
                <p><strong>Difficulty:</strong> {lab.difficulty}</p>
                <h3>Required knowledge</h3>
                {lab.required_knowledge.length ? (
                  <ul>{lab.required_knowledge.map((item) => <li key={item}>{item}</li>)}</ul>
                ) : <p className="account-muted">No prerequisites in prior knowledge are listed.</p>}
                <h3>Lab prerequisites</h3>
                {lab.prerequisites.length ? (
                  <ul>{lab.prerequisites.map((item) => (
                    <li key={item.slug}>
                      {item.is_completed ? "Complete · " : "Required · "}
                      <Link href={`/practice/${encodeURIComponent(item.slug)}`}>{item.title}</Link>
                    </li>
                  ))}</ul>
                ) : <p className="account-muted">No prior labs required.</p>}
              </aside>
            </div>
            <section className="account-panel practice-instructions">
              <h2>Instructions preview</h2>
              <SafeMarkdown className="practice-markdown" source={lab.instructions_markdown} />
              <p className="account-muted">Checkpoint answers are validated by the server and are not included in this page.</p>
            </section>
          </>
        ) : null}
      </div>
    </main>
  );
}
