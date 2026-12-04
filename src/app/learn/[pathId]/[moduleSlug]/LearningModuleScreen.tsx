"use client";

import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { ApiError, apiRequest } from "@/shared/api/client";
import type { LearningPathDetail } from "@/modules/academy/contracts";
import SafeMarkdown from "@/components/markdown/SafeMarkdown";

export default function LearningModuleScreen({ pathId, moduleSlug }: { pathId: string; moduleSlug: string }) {
  const router = useRouter();
  const [detail, setDetail] = useState<LearningPathDetail | null>(null);
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);
  const [notice, setNotice] = useState("");

  useEffect(() => {
    apiRequest<LearningPathDetail>(`/users/me/learning-paths/${pathId}`)
      .then(setDetail)
      .catch((reason: unknown) => {
        if (reason instanceof ApiError && reason.status === 401) {
          router.replace(`/login?next=/learn/${pathId}/${moduleSlug}`);
          return;
        }
        setError(reason instanceof Error ? reason.message : "The lesson could not be loaded.");
      });
  }, [pathId, moduleSlug, router]);

  const index = detail?.modules.findIndex((module) => module.slug === moduleSlug) ?? -1;
  const learningModule = index >= 0 ? detail?.modules[index] : undefined;
  const nextModule = useMemo(() => detail?.modules[index + 1], [detail, index]);

  async function complete() {
    if (!learningModule || learningModule.completed) return;
    setSaving(true);
    setNotice("");
    try {
      await apiRequest(`/users/me/learning-progress/${learningModule.progress_id}`, {
        method: "PATCH",
        body: JSON.stringify({ completed: true }),
      });
      setDetail((current) => current ? {
        ...current,
        modules: current.modules.map((item) => item.id === learningModule.id ? { ...item, completed: true } : item),
      } : current);
      setNotice("Lesson marked complete.");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Lesson progress could not be saved.");
    } finally {
      setSaving(false);
    }
  }

  return (
    <main className="account-page">
      <div className="account-container">
        <Link className="account-back-link" href={`/learn/${pathId}`}>← {detail?.path.title ?? "Learning path"}</Link>
        {error ? <p className="auth-alert auth-alert-error" role="alert">{error}</p> : null}
        {!detail && !error ? <p className="auth-loading" role="status">Loading lesson…</p> : null}
        {detail && !learningModule ? <section className="account-panel"><h1>Lesson not found</h1><p className="account-muted">This lesson is not part of the selected learning path.</p></section> : null}
        {detail && learningModule ? <>
          <header className="account-header"><div><p className="eyebrow">{detail.path.title} · Module {learningModule.position}</p><h1>{learningModule.title}</h1></div></header>
          <article className="account-panel academy-lesson-content">
            {learningModule.content_markdown.trim() ? <SafeMarkdown className="ctf-description" source={learningModule.content_markdown} /> : <p className="account-muted">Lesson content is being prepared. Check back soon.</p>}
          </article>
          {notice ? <p className="auth-alert auth-alert-success" role="status">{notice}</p> : null}
          <div className="academy-lesson-actions">
            <button className="button button-primary" type="button" disabled={learningModule.completed || saving} onClick={() => void complete()}>
              {saving ? "Saving…" : learningModule.completed ? "Completed" : "Mark lesson complete"}
            </button>
            {nextModule ? <Link className="button button-secondary" href={`/learn/${pathId}/${nextModule.slug}`}>Next: {nextModule.title}</Link> : <Link className="button button-secondary" href={`/learn/${pathId}`}>Back to path</Link>}
          </div>
        </> : null}
      </div>
    </main>
  );
}
