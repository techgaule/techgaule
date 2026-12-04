"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { ApiError, apiRequest } from "@/shared/api/client";
import type { AuthoringModule } from "@/modules/academy/contracts";

type Items<T> = { items: T[] };

export default function AcademyAuthoring() {
  const router = useRouter();
  const [modules, setModules] = useState<AuthoringModule[]>([]);
  const [drafts, setDrafts] = useState<Record<string, string>>({});
  const [loading, setLoading] = useState(true);
  const [busyId, setBusyId] = useState("");
  const [error, setError] = useState("");
  const [savedId, setSavedId] = useState("");

  useEffect(() => {
    apiRequest<Items<AuthoringModule>>("/academy/admin/modules")
      .then(({ items }) => {
        setModules(items);
        setDrafts(Object.fromEntries(items.map((item) => [item.id, item.content_markdown])));
      })
      .catch((reason: unknown) => {
        if (reason instanceof ApiError && reason.status === 401) {
          router.replace("/login?next=/academy/admin");
          return;
        }
        setError(reason instanceof Error ? reason.message : "Academy content could not be loaded.");
      })
      .finally(() => setLoading(false));
  }, [router]);

  async function save(module: AuthoringModule) {
    setBusyId(module.id);
    setError("");
    setSavedId("");
    try {
      const result = await apiRequest<{ id: string; content_markdown: string }>(
        `/academy/admin/modules/${module.id}/content`,
        { method: "PUT", body: JSON.stringify({ content_markdown: drafts[module.id] ?? "" }) },
      );
      setModules((current) => current.map((item) => item.id === module.id ? { ...item, content_markdown: result.content_markdown } : item));
      setSavedId(module.id);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Lesson content could not be saved.");
    } finally {
      setBusyId("");
    }
  }

  return (
    <main className="account-page">
      <div className="account-container">
        <Link className="account-back-link" href="/dashboard">← Dashboard</Link>
        <header className="account-header"><div><p className="eyebrow">Platform administration</p><h1>Academy content</h1><p className="account-muted">Write lesson content in Markdown. Only platform administrators can load or save this page.</p></div></header>
        {error ? <p className="auth-alert auth-alert-error" role="alert">{error}</p> : null}
        {loading ? <p className="auth-loading" role="status">Loading lessons…</p> : null}
        {!loading && modules.length === 0 && !error ? <section className="account-panel"><p className="account-muted">No learning modules are available.</p></section> : null}
        <div className="academy-editor-list">
          {modules.map((module) => <section className="account-panel academy-editor" key={module.id}>
            <div className="account-panel-heading"><div><p className="eyebrow">{module.path_title} · Module {module.position}</p><h2>{module.title}</h2></div><span>{module.published ? "Published" : "Draft"}</span></div>
            <label className="auth-field" htmlFor={`lesson-${module.id}`}>Lesson content (Markdown)
              <textarea id={`lesson-${module.id}`} rows={14} maxLength={50000} value={drafts[module.id] ?? ""} onChange={(event) => setDrafts((current) => ({ ...current, [module.id]: event.target.value }))} />
            </label>
            <div className="academy-editor-actions"><span>{(drafts[module.id] ?? "").length.toLocaleString()} / 50,000 characters</span><button className="button button-primary" type="button" disabled={busyId !== "" || drafts[module.id] === module.content_markdown} onClick={() => void save(module)}>{busyId === module.id ? "Saving…" : savedId === module.id ? "Saved" : "Save lesson"}</button></div>
          </section>)}
        </div>
      </div>
    </main>
  );
}
