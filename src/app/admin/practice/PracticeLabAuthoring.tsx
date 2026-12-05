"use client";

import Link from "next/link";
import { useCallback, useEffect, useState, type FormEvent } from "react";
import { apiRequest } from "@/shared/api/client";
import type {
  Items,
  LabAuthor,
  LabAuthorCapabilities,
  LabAuthorRecord,
  LabAuthorVersion,
  LabCategory,
} from "@/modules/practice/contracts";

type CheckpointForm = {
  id?: string;
  title: string;
  prompt: string;
  is_required: boolean;
  answer: string;
};

type EditorForm = {
  slug: string;
  category_slug: string;
  title: string;
  summary: string;
  description_markdown: string;
  learning_objectives: string;
  required_knowledge: string;
  instructions_markdown: string;
  difficulty: "beginner" | "easy" | "medium" | "hard";
  estimated_minutes: string;
  prerequisites: string[];
  checkpoints: CheckpointForm[];
};

type EditorTarget = { labId: string; versionId: string; isDraft: boolean } | null;
type SaveResult = { id: string; slug: string; version: LabAuthorVersion } | LabAuthorVersion;

function isSaveEnvelope(
  result: SaveResult,
): result is { id: string; slug: string; version: LabAuthorVersion } {
  return "version" in result;
}

const blankForm = (category_slug = ""): EditorForm => ({
  slug: "",
  category_slug,
  title: "",
  summary: "",
  description_markdown: "",
  learning_objectives: "",
  required_knowledge: "",
  instructions_markdown: "",
  difficulty: "beginner",
  estimated_minutes: "20",
  prerequisites: [],
  checkpoints: [{ title: "", prompt: "", is_required: true, answer: "" }],
});

function errorText(reason: unknown): string {
  return reason instanceof Error ? reason.message : "Could not complete the Practice Lab request.";
}

function lines(value: string): string[] {
  return value.split("\n").map((item) => item.trim()).filter(Boolean);
}

function toForm(version: LabAuthorVersion, slug: string, isDraft: boolean): EditorForm {
  return {
    slug,
    category_slug: version.category_slug,
    title: version.title,
    summary: version.summary,
    description_markdown: version.description_markdown,
    learning_objectives: version.learning_objectives.join("\n"),
    required_knowledge: version.required_knowledge.join("\n"),
    instructions_markdown: version.instructions_markdown,
    difficulty: version.difficulty,
    estimated_minutes: String(version.estimated_minutes),
    prerequisites: [...version.prerequisites],
    checkpoints: version.checkpoints.map((checkpoint) => ({
      ...(isDraft ? { id: checkpoint.id } : {}),
      title: checkpoint.title,
      prompt: checkpoint.prompt,
      is_required: checkpoint.is_required,
      answer: "",
    })),
  };
}

export default function PracticeLabAuthoring() {
  const [capabilities, setCapabilities] = useState<LabAuthorCapabilities | null>(null);
  const [records, setRecords] = useState<LabAuthorRecord[]>([]);
  const [publishedLabs, setPublishedLabs] = useState<{ id: string; slug: string; title: string }[]>([]);
  const [categories, setCategories] = useState<LabCategory[]>([]);
  const [authors, setAuthors] = useState<LabAuthor[]>([]);
  const [form, setForm] = useState<EditorForm>(blankForm());
  const [target, setTarget] = useState<EditorTarget>(null);
  const [editorOpen, setEditorOpen] = useState(false);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [authorUsername, setAuthorUsername] = useState("");
  const [categoryForm, setCategoryForm] = useState({ id: "", slug: "", name: "", description: "", is_active: true });

  const load = useCallback(async () => {
    try {
      const currentCapabilities = await apiRequest<LabAuthorCapabilities>("/labs/admin/capabilities");
      setCapabilities(currentCapabilities);
      setError("");
      if (!currentCapabilities.can_author) {
        setRecords([]);
        setPublishedLabs([]);
        setCategories([]);
        setAuthors([]);
        return;
      }
      const [labResult, publishedLabResult, categoryResult, authorResult] = await Promise.all([
        apiRequest<Items<LabAuthorRecord>>("/labs/admin/labs"),
        apiRequest<Items<{ id: string; slug: string; title: string }>>("/labs"),
        currentCapabilities.can_manage_categories
          ? apiRequest<Items<LabCategory>>("/labs/admin/categories")
          : apiRequest<Items<LabCategory>>("/labs/categories"),
        currentCapabilities.can_manage_categories
          ? apiRequest<Items<LabAuthor>>("/labs/admin/authors")
          : Promise.resolve({ items: [] }),
      ]);
      setRecords(labResult.items);
      setPublishedLabs(publishedLabResult.items);
      setCategories(categoryResult.items);
      setAuthors(authorResult.items);
      setForm((current) => current.category_slug || categoryResult.items.length === 0
        ? current
        : { ...current, category_slug: categoryResult.items[0].slug });
    } catch (reason) {
      setError(errorText(reason));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void Promise.resolve().then(load);
  }, [load]);

  function editVersion(record: LabAuthorRecord, version: LabAuthorVersion) {
    const isDraft = version.status === "draft";
    setEditorOpen(true);
    setTarget({ labId: record.id, versionId: version.id, isDraft });
    setForm(toForm(version, record.slug, isDraft));
    setError("");
    setNotice(isDraft
      ? "Editing this unpublished draft. Leave an answer blank to keep its existing verifier."
      : "This version is immutable. Saving creates a new draft; enter answers for its new checkpoints.");
  }

  function newLab() {
    setEditorOpen(true);
    setTarget(null);
    setForm(blankForm(categories[0]?.slug ?? ""));
    setError("");
    setNotice("");
  }

  async function saveDraft(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");
    setNotice("");
    const body = {
      category_slug: form.category_slug,
      title: form.title.trim(),
      summary: form.summary.trim(),
      description_markdown: form.description_markdown,
      learning_objectives: lines(form.learning_objectives),
      required_knowledge: lines(form.required_knowledge),
      instructions_markdown: form.instructions_markdown,
      difficulty: form.difficulty,
      estimated_minutes: Number(form.estimated_minutes),
      prerequisites: form.prerequisites,
      checkpoints: form.checkpoints.map((checkpoint) => ({
        ...(checkpoint.id ? { id: checkpoint.id } : {}),
        title: checkpoint.title.trim(),
        prompt: checkpoint.prompt,
        is_required: checkpoint.is_required,
        ...(checkpoint.answer.trim() ? { answer: checkpoint.answer } : {}),
      })),
    };
    try {
      let result: SaveResult;
      if (!target) {
        result = await apiRequest<SaveResult>("/labs/admin/labs", {
          method: "POST",
          body: JSON.stringify({ ...body, slug: form.slug.trim() }),
        });
      } else if (target.isDraft) {
        result = await apiRequest<LabAuthorVersion>(`/labs/admin/versions/${target.versionId}`, {
          method: "PUT",
          body: JSON.stringify(body),
        });
      } else {
        result = await apiRequest<SaveResult>(`/labs/admin/labs/${target.labId}/versions`, {
          method: "POST",
          body: JSON.stringify(body),
        });
      }
      if (isSaveEnvelope(result)) {
        setTarget({ labId: result.id, versionId: result.version.id, isDraft: true });
        setForm(toForm(result.version, result.slug, true));
      } else if (target) {
        setTarget({ ...target, versionId: result.id, isDraft: true });
        setForm(toForm(result, form.slug, true));
      }
      setNotice("Draft saved. It remains unpublished until a platform administrator publishes it.");
      await load();
    } catch (reason) {
      setError(errorText(reason));
    } finally {
      setBusy(false);
    }
  }

  async function publish(versionId: string) {
    setBusy(true);
    setError("");
    setNotice("");
    try {
      await apiRequest(`/labs/admin/versions/${versionId}/publish`, { method: "POST" });
      setNotice("Lab version published.");
      await load();
    } catch (reason) {
      setError(errorText(reason));
    } finally {
      setBusy(false);
    }
  }

  async function unpublish(versionId: string) {
    if (!window.confirm("Unpublish this version? Existing attempts remain pinned to it.")) return;
    setBusy(true);
    setError("");
    setNotice("");
    try {
      await apiRequest(`/labs/admin/versions/${versionId}/unpublish`, { method: "POST" });
      setNotice("Lab version unpublished.");
      await load();
    } catch (reason) {
      setError(errorText(reason));
    } finally {
      setBusy(false);
    }
  }

  async function grantAuthor(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");
    setNotice("");
    try {
      await apiRequest("/labs/admin/authors", {
        method: "POST",
        body: JSON.stringify({ username: authorUsername.trim() }),
      });
      setAuthorUsername("");
      setNotice("Practice Lab author access granted.");
      await load();
    } catch (reason) {
      setError(errorText(reason));
    } finally {
      setBusy(false);
    }
  }

  async function revokeAuthor(authorId: string) {
    setBusy(true);
    setError("");
    try {
      await apiRequest(`/labs/admin/authors/${authorId}`, { method: "DELETE" });
      setNotice("Practice Lab author access revoked.");
      await load();
    } catch (reason) {
      setError(errorText(reason));
    } finally {
      setBusy(false);
    }
  }

  async function saveCategory(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");
    setNotice("");
    const { id, ...body } = categoryForm;
    try {
      await apiRequest(id ? `/labs/admin/categories/${id}` : "/labs/admin/categories", {
        method: id ? "PUT" : "POST",
        body: JSON.stringify(body),
      });
      setCategoryForm({ id: "", slug: "", name: "", description: "", is_active: true });
      setNotice("Category saved.");
      await load();
    } catch (reason) {
      setError(errorText(reason));
    } finally {
      setBusy(false);
    }
  }

  function updateCheckpoint(index: number, patch: Partial<CheckpointForm>) {
    setForm((current) => ({
      ...current,
      checkpoints: current.checkpoints.map((checkpoint, itemIndex) => (
        itemIndex === index ? { ...checkpoint, ...patch } : checkpoint
      )),
    }));
  }

  if (loading || !capabilities) {
    return <main className="account-page practice-page"><div className="account-container"><section className="account-panel"><p className="auth-loading" role="status" aria-live="polite">Checking Practice Lab permissions…</p></section></div></main>;
  }

  return (
    <main className="account-page practice-page">
      <div className="account-container practice-admin-container">
        <nav className="practice-breadcrumb" aria-label="Breadcrumb">
          <Link href="/practice">Practice Labs</Link><span aria-hidden="true">/</span><span>Authoring</span>
        </nav>
        <header className="account-header">
          <div><p className="eyebrow">Content management</p><h1>Practice Lab Studio</h1><p className="account-muted">Create guided, content-only exercises. Published versions are immutable.</p></div>
          <Link className="button button-secondary" href="/practice">Learner catalogue</Link>
        </header>
        {error ? <p className="auth-alert auth-alert-error" role="alert">{error}</p> : null}
        {notice ? <p className="auth-alert auth-alert-success" role="status">{notice}</p> : null}
        {!capabilities.can_author ? (
          <section className="account-panel" role="status">
            <h2>Practice Lab access required</h2>
            <p className="account-muted">You do not have the Practice Lab author or publishing capability for this management workspace. Platform administrators grant author access separately from publishing access.</p>
          </section>
        ) : (
          <>
            <section className="account-panel practice-admin-list">
              <div className="account-panel-heading">
                <div><h2>Labs and versions</h2><p>Drafts are private to their author and platform administrators.</p></div>
                <button className="button button-primary" type="button" onClick={newLab}>Create lab</button>
              </div>
              {records.length ? records.map((record) => (
                <article className="practice-admin-record" key={record.id}>
                  <div className="practice-admin-record-heading"><h3>{record.slug}</h3><span>{record.versions.length} version{record.versions.length === 1 ? "" : "s"}</span></div>
                  {record.versions.map((version) => (
                    <div className="practice-admin-version" key={version.id}>
                      <div><strong>{version.title} · v{version.version_number}</strong><span className={`practice-version-status practice-version-${version.status}`}>{version.status}</span></div>
                      <div className="practice-header-actions">
                        {version.status !== "retired" ? (
                          <button className="button button-secondary" type="button" onClick={() => editVersion(record, version)}>
                            {version.status === "draft" ? "Edit draft" : "Create new version"}
                          </button>
                        ) : null}
                        {version.status === "draft" && capabilities.can_publish ? (
                          <button className="button button-primary" type="button" disabled={busy} onClick={() => void publish(version.id)}>Publish</button>
                        ) : null}
                        {version.status === "published" && capabilities.can_publish ? (
                          <button className="button button-secondary" type="button" disabled={busy} onClick={() => void unpublish(version.id)}>Unpublish</button>
                        ) : null}
                      </div>
                    </div>
                  ))}
                </article>
              )) : <p className="account-muted">No drafts or published labs yet.</p>}
            </section>

            {editorOpen || !records.length ? (
              <section className="account-panel practice-editor">
                <div className="account-panel-heading">
                  <div><h2>{target ? (target.isDraft ? "Edit lab draft" : "Create a version draft") : "Create a lab"}</h2><p>Answers are never returned by the API. Existing draft answers can be retained by leaving the field empty.</p></div>
                  {target ? <button className="button button-secondary" type="button" onClick={newLab}>New lab</button> : null}
                </div>
                <form onSubmit={(event) => void saveDraft(event)}>
                  {!target ? (
                    <label className="practice-form-field">
                      <span>URL slug</span>
                      <input value={form.slug} onChange={(event) => setForm((current) => ({ ...current, slug: event.target.value }))} pattern="[a-z0-9]+(?:-[a-z0-9]+)*" required />
                    </label>
                  ) : <p className="practice-form-slug">Lab slug: <strong>{form.slug}</strong></p>}
                  <div className="practice-form-grid">
                    <label className="practice-form-field"><span>Title</span><input value={form.title} onChange={(event) => setForm((current) => ({ ...current, title: event.target.value }))} maxLength={160} required /></label>
                    <label className="practice-form-field"><span>Category</span><select value={form.category_slug} onChange={(event) => setForm((current) => ({ ...current, category_slug: event.target.value }))} required><option value="">Select category</option>{categories.filter((category) => category.is_active).map((category) => <option value={category.slug} key={category.id}>{category.name}</option>)}</select></label>
                    <label className="practice-form-field"><span>Difficulty</span><select value={form.difficulty} onChange={(event) => setForm((current) => ({ ...current, difficulty: event.target.value as EditorForm["difficulty"] }))}>{["beginner", "easy", "medium", "hard"].map((item) => <option value={item} key={item}>{item}</option>)}</select></label>
                    <label className="practice-form-field"><span>Estimated minutes</span><input type="number" min={1} max={10080} value={form.estimated_minutes} onChange={(event) => setForm((current) => ({ ...current, estimated_minutes: event.target.value }))} required /></label>
                  </div>
                  <label className="practice-form-field"><span>Summary</span><input value={form.summary} onChange={(event) => setForm((current) => ({ ...current, summary: event.target.value }))} maxLength={500} required /></label>
                  <label className="practice-form-field"><span>Description (Markdown)</span><textarea value={form.description_markdown} onChange={(event) => setForm((current) => ({ ...current, description_markdown: event.target.value }))} maxLength={12000} rows={4} required /></label>
                  <div className="practice-form-grid">
                    <label className="practice-form-field"><span>Learning objectives (one per line)</span><textarea value={form.learning_objectives} onChange={(event) => setForm((current) => ({ ...current, learning_objectives: event.target.value }))} rows={4} required /></label>
                    <label className="practice-form-field"><span>Required knowledge (one per line)</span><textarea value={form.required_knowledge} onChange={(event) => setForm((current) => ({ ...current, required_knowledge: event.target.value }))} rows={4} /></label>
                  </div>
                  <label className="practice-form-field"><span>Instructions (Markdown)</span><textarea value={form.instructions_markdown} onChange={(event) => setForm((current) => ({ ...current, instructions_markdown: event.target.value }))} maxLength={50000} rows={9} required /></label>
                  {records.length ? (
                    <label className="practice-form-field"><span>Prerequisite labs (select multiple)</span>
                      <select multiple value={form.prerequisites} onChange={(event) => setForm((current) => ({ ...current, prerequisites: Array.from(event.target.selectedOptions, (option) => option.value) }))}>
                        {publishedLabs.filter((lab) => lab.id !== target?.labId).map((lab) => <option value={lab.id} key={lab.id}>{lab.title} ({lab.slug})</option>)}
                      </select>
                    </label>
                  ) : null}
                  <div className="practice-checkpoint-editor">
                    <div className="account-panel-heading"><div><h3>Checkpoints</h3><p>At least one checkpoint must be required before publishing.</p></div><button className="button button-secondary" type="button" onClick={() => setForm((current) => ({ ...current, checkpoints: [...current.checkpoints, { title: "", prompt: "", is_required: true, answer: "" }] }))}>Add checkpoint</button></div>
                    {form.checkpoints.map((checkpoint, index) => (
                      <fieldset className="practice-checkpoint-form" key={checkpoint.id ?? `new-${index}`}>
                        <legend>Checkpoint {index + 1}</legend>
                        <label className="practice-form-field"><span>Title</span><input value={checkpoint.title} onChange={(event) => updateCheckpoint(index, { title: event.target.value })} maxLength={160} required /></label>
                        <label className="practice-form-field"><span>Prompt (Markdown)</span><textarea value={checkpoint.prompt} onChange={(event) => updateCheckpoint(index, { prompt: event.target.value })} maxLength={8000} rows={3} required /></label>
                        <label className="practice-form-field"><span>Correct answer {target?.isDraft ? "(leave blank to retain)" : ""}</span><input type="password" value={checkpoint.answer} onChange={(event) => updateCheckpoint(index, { answer: event.target.value })} maxLength={1000} required={!target?.isDraft} autoComplete="new-password" /></label>
                        <label className="practice-checkbox"><input type="checkbox" checked={checkpoint.is_required} onChange={(event) => updateCheckpoint(index, { is_required: event.target.checked })} /><span>Required to complete this lab</span></label>
                        {form.checkpoints.length > 1 ? <button className="button button-secondary" type="button" onClick={() => setForm((current) => ({ ...current, checkpoints: current.checkpoints.filter((_, itemIndex) => itemIndex !== index) }))}>Remove checkpoint</button> : null}
                      </fieldset>
                    ))}
                  </div>
                  <button className="button button-primary" type="submit" disabled={busy}>{busy ? "Saving…" : "Save draft"}</button>
                </form>
              </section>
            ) : null}

            {capabilities.can_manage_categories ? (
              <section className="account-panel practice-admin-support">
                <h2>Lab authors</h2>
                <form className="practice-inline-form" onSubmit={(event) => void grantAuthor(event)}>
                  <label className="practice-form-field"><span>Grant author access by username</span><input value={authorUsername} onChange={(event) => setAuthorUsername(event.target.value)} minLength={3} maxLength={32} required /></label>
                  <button className="button button-primary" type="submit" disabled={busy}>Grant access</button>
                </form>
                {authors.map((author) => <div className="practice-admin-version" key={author.id}><span>{author.username} · {author.status}</span><button className="button button-secondary" type="button" disabled={busy} onClick={() => void revokeAuthor(author.id)}>Revoke</button></div>)}
              </section>
            ) : null}

            {capabilities.can_manage_categories ? (
              <section className="account-panel practice-admin-support">
                <h2>Lab categories</h2>
                <form className="practice-inline-form" onSubmit={(event) => void saveCategory(event)}>
                  <label className="practice-form-field"><span>Slug</span><input value={categoryForm.slug} onChange={(event) => setCategoryForm((current) => ({ ...current, slug: event.target.value }))} pattern="[a-z0-9]+(?:-[a-z0-9]+)*" required /></label>
                  <label className="practice-form-field"><span>Name</span><input value={categoryForm.name} onChange={(event) => setCategoryForm((current) => ({ ...current, name: event.target.value }))} required /></label>
                  <label className="practice-form-field"><span>Description</span><input value={categoryForm.description} onChange={(event) => setCategoryForm((current) => ({ ...current, description: event.target.value }))} /></label>
                  <label className="practice-checkbox"><input type="checkbox" checked={categoryForm.is_active} onChange={(event) => setCategoryForm((current) => ({ ...current, is_active: event.target.checked }))} /><span>Active</span></label>
                  <button className="button button-primary" type="submit" disabled={busy}>{categoryForm.id ? "Update category" : "Add category"}</button>
                  {categoryForm.id ? <button className="button button-secondary" type="button" onClick={() => setCategoryForm({ id: "", slug: "", name: "", description: "", is_active: true })}>Cancel edit</button> : null}
                </form>
                {categories.map((category) => (
                  <div className="practice-admin-version" key={category.id}>
                    <span>{category.name} · {category.slug} · {category.is_active ? "active" : "inactive"}</span>
                    <button className="button button-secondary" type="button" onClick={() => setCategoryForm({ id: category.id, slug: category.slug, name: category.name, description: category.description, is_active: category.is_active })}>Edit</button>
                  </div>
                ))}
              </section>
            ) : null}
          </>
        )}
      </div>
    </main>
  );
}
