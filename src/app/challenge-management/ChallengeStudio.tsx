"use client";

import { useEffect, useState, type ReactNode } from "react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import SafeMarkdown from "@/components/markdown/SafeMarkdown";
import { ApiError, apiRequest, apiUrl } from "@/lib/api";

type Review = {
  id: string;
  reviewer_id: string;
  decision: "requested_changes" | "approved" | "rejected";
  comment: string;
  created_at: string;
};

type Attachment = {
  id: string;
  original_filename: string;
  media_type: string;
  size_bytes: number;
  sha256: string;
  created_at: string;
};

type ChallengeDraft = {
  id: string;
  title: string;
  short_description: string;
  category: string;
  difficulty: string;
  description_markdown: string;
  description_html: string;
  learning_objectives: string[];
  prerequisites: string[];
  challenge_type: string;
  point_value: number;
  author_id: string;
  reviewer_id: string | null;
  status:
    | "draft"
    | "in_review"
    | "changes_requested"
    | "approved"
    | "publishing"
    | "publishing_failed"
    | "reconciliation_required"
    | "published"
    | "archived";
  publish_status: "not_started" | "pending" | "failed" | "published";
  publish_error_code: string | null;
  has_flag: boolean;
  ctfd_challenge_id: number | null;
  created_at: string;
  updated_at: string;
  published_at: string | null;
  reviews: Review[];
  attachments: Attachment[];
  can_edit: boolean;
  can_review: boolean;
  can_publish: boolean;
  can_retry_publish: boolean;
  can_recover_publish: boolean;
  can_reconcile_publish: boolean;
  publish_attempts: PublishAttempt[];
  audit_events: ChallengeAuditEvent[];
};

type PublishAttempt = {
  id: string;
  actor_user_id: string;
  attempt_number: number;
  outcome: "in_progress" | "published" | "failed" | "outcome_unknown";
  error_code: string | null;
  ctfd_challenge_id: number | null;
  created_at: string;
  completed_at: string | null;
};

type ChallengeAuditEvent = {
  id: string;
  actor_user_id: string | null;
  event_type: string;
  created_at: string;
};

type AdminSummary = {
  drafts: number;
  pending_reviews: number;
  approved: number;
  publishing: number;
  published: number;
  publishing_failures: number;
  reconciliation_required: number;
  archived: number;
};

type AdminChallengePage = {
  items: ChallengeDraft[];
  total: number;
  page: number;
  page_size: number;
};

type CtfdVerification = {
  ctfd_challenge_id: number;
  state: "visible" | "hidden" | "locked";
  verified_at: string;
  title: string;
  category: string;
  point_value: number;
};

type Capabilities = { can_author: boolean; can_review: boolean; can_publish: boolean };
type EditorValues = {
  title: string;
  short_description: string;
  category: string;
  difficulty: string;
  description_markdown: string;
  learning_objectives: string;
  prerequisites: string;
  point_value: string;
  flag: string;
};

const categories = [
  "Web Security",
  "Digital Forensics",
  "Cryptography",
  "Reverse Engineering",
  "Binary Exploitation",
  "Network Security",
  "OSINT",
  "Linux and System Security",
  "Miscellaneous",
];
const difficulties = ["beginner", "easy", "intermediate", "advanced", "expert"];

function errorText(reason: unknown, fallback: string): string {
  return reason instanceof Error ? reason.message : fallback;
}

function statusLabel(status: ChallengeDraft["status"]): string {
  return status.replaceAll("_", " ").replace(/\b\w/g, (letter) => letter.toUpperCase());
}

function PageFrame({ children }: { children: ReactNode }) {
  return (
    <main className="challenge-studio">
      <div className="challenge-studio-shell">{children}</div>
    </main>
  );
}

function PageHeader({ eyebrow, title, description }: { eyebrow: string; title: string; description: string }) {
  return (
    <header className="studio-header">
      <div>
        <Link href="/dashboard" className="studio-back">← Learner dashboard</Link>
        <p className="studio-eyebrow">{eyebrow}</p>
        <h1>{title}</h1>
        <p>{description}</p>
      </div>
      <Link className="studio-button studio-button-muted" href="/challenge-management">Challenge studio</Link>
    </header>
  );
}

function DraftCard({ draft }: { draft: ChallengeDraft }) {
  return (
    <Link className="studio-draft-card" href={`/challenge-management/drafts/${draft.id}`}>
      <div className="studio-card-topline">
        <span className={`studio-status studio-status-${draft.status}`}>{statusLabel(draft.status)}</span>
        <span>{draft.point_value} pts</span>
      </div>
      <h3>{draft.title}</h3>
      <p>{draft.short_description}</p>
      <div className="studio-card-meta">
        <span>{draft.category}</span>
        <span>{draft.difficulty}</span>
        <span>Updated {new Date(draft.updated_at).toLocaleDateString()}</span>
      </div>
    </Link>
  );
}

export function ChallengeStudioHome() {
  const router = useRouter();
  const [capabilities, setCapabilities] = useState<Capabilities | null>(null);
  const [drafts, setDrafts] = useState<ChallengeDraft[]>([]);
  const [reviewCount, setReviewCount] = useState(0);
  const [error, setError] = useState("");
  const [adminSummary, setAdminSummary] = useState<AdminSummary | null>(null);
  const [adminPage, setAdminPage] = useState<AdminChallengePage | null>(null);
  const [adminSearch, setAdminSearch] = useState("");
  const [submittedSearch, setSubmittedSearch] = useState("");
  const [adminStatus, setAdminStatus] = useState("");
  const [adminPageNumber, setAdminPageNumber] = useState(1);
  const [adminError, setAdminError] = useState("");
  const [adminRefresh, setAdminRefresh] = useState(0);
  const adminLoading = capabilities?.can_publish === true && adminPage === null && !adminError;

  useEffect(() => {
    let active = true;
    apiRequest<Capabilities>("/challenge-management/capabilities")
      .then(async (value) => {
        if (!active) return;
        setCapabilities(value);
        const [ownDrafts, reviewQueue, summary] = await Promise.all([
          value.can_author
            ? apiRequest<ChallengeDraft[]>("/challenge-management/drafts")
            : Promise.resolve([]),
          value.can_review
            ? apiRequest<ChallengeDraft[]>("/challenge-management/reviews")
            : Promise.resolve([]),
          value.can_publish
            ? apiRequest<AdminSummary>("/challenge-management/admin/summary")
            : Promise.resolve(null),
        ]);
        if (active) {
          setDrafts(ownDrafts);
          setReviewCount(reviewQueue.length);
          setAdminSummary(summary);
        }
      })
      .catch((reason: unknown) => {
        if (!active) return;
        if (reason instanceof ApiError && reason.status === 401) {
          router.replace("/login?next=/challenge-management");
          return;
        }
        setError(errorText(reason, "Could not load challenge studio."));
      });
    return () => {
      active = false;
    };
  }, [router]);

  useEffect(() => {
    if (!capabilities?.can_publish) return;
    let active = true;
    const params = new URLSearchParams({
      page: String(adminPageNumber),
      page_size: "10",
    });
    if (submittedSearch.trim()) params.set("search", submittedSearch.trim());
    if (adminStatus) params.set("status", adminStatus);
    apiRequest<AdminChallengePage>(`/challenge-management/admin/challenges?${params}`)
      .then((value) => {
        if (active) {
          setAdminPage(value);
          setAdminError("");
        }
      })
      .catch((reason: unknown) => {
        if (!active) return;
        if (reason instanceof ApiError && reason.status === 401) {
          router.replace("/login?next=/challenge-management");
          return;
        }
        setAdminError(
          reason instanceof ApiError && reason.status === 403
            ? "Administrator access is required to view challenge operations."
            : errorText(reason, "Could not load challenge administration."),
        );
      });
    return () => {
      active = false;
    };
  }, [adminPageNumber, adminRefresh, adminStatus, capabilities?.can_publish, router, submittedSearch]);

  return (
    <PageFrame>
      <PageHeader
        eyebrow="M6.2 · Challenge operations"
        title="Challenge studio"
        description="Author, review, publish, and administer individual practice challenges with a clear audit trail."
      />
      {error ? <p className="studio-alert" role="alert">{error}</p> : null}
      {!capabilities && !error ? <p className="studio-loading" role="status">Loading permissions…</p> : null}
      {capabilities ? (
        <>
          <section className="studio-overview" aria-label="Challenge workflow overview">
            <article><span>Your drafts</span><strong>{drafts.length}</strong><small>Owned by you</small></article>
            <article><span>Review queue</span><strong>{reviewCount}</strong><small>Awaiting an independent review</small></article>
            <article><span>Publishing</span><strong>CTFd</strong><small>Scoring and validation stay there</small></article>
          </section>
          <section className="studio-actions">
            {capabilities.can_author ? (
              <Link className="studio-button studio-button-primary" href="/challenge-management/new">＋ Create challenge</Link>
            ) : null}
            {capabilities.can_review ? (
              <Link className="studio-button studio-button-muted" href="/challenge-management/review">
                Review queue{reviewCount ? ` · ${reviewCount}` : ""}
              </Link>
            ) : null}
          </section>
          {capabilities.can_publish ? (
            <section className="studio-section" aria-label="Challenge administration">
              <div className="studio-section-heading">
                <div>
                  <p className="studio-eyebrow">Operational management</p>
                  <h2>Challenge administration</h2>
                </div>
              </div>
              {adminSummary ? (
                <div className="studio-overview studio-admin-overview">
                  <article><span>Drafts</span><strong>{adminSummary.drafts}</strong><small>Draft and changes requested</small></article>
                  <article><span>Pending reviews</span><strong>{adminSummary.pending_reviews}</strong><small>Awaiting an independent decision</small></article>
                  <article><span>Approved</span><strong>{adminSummary.approved}</strong><small>Ready to publish</small></article>
                  <article><span>Publishing</span><strong>{adminSummary.publishing}</strong><small>Operation in progress</small></article>
                  <article><span>Published</span><strong>{adminSummary.published}</strong><small>Confirmed by CTFd</small></article>
                  <article><span>Publishing failures</span><strong>{adminSummary.publishing_failures}</strong><small>Review retry or reconciliation</small></article>
                  <article><span>Reconciliation required</span><strong>{adminSummary.reconciliation_required}</strong><small>Manual CTFd verification required</small></article>
                  <article><span>Archived</span><strong>{adminSummary.archived}</strong><small>Archived in TechGaule</small></article>
                </div>
              ) : null}
              <form
                className="studio-admin-filters"
                onSubmit={(event) => {
                  event.preventDefault();
                  setAdminPage(null);
                  setAdminError("");
                  setAdminPageNumber(1);
                  setSubmittedSearch(adminSearch);
                  setAdminRefresh((refresh) => refresh + 1);
                }}
              >
                <label className="studio-field">
                  Search challenges
                  <input value={adminSearch} onChange={(event) => setAdminSearch(event.target.value)} maxLength={120} />
                </label>
                <label className="studio-field">
                  Filter by status
                  <select value={adminStatus} onChange={(event) => {
                    setAdminPage(null);
                    setAdminError("");
                    setAdminStatus(event.target.value);
                    setAdminPageNumber(1);
                  }}>
                    <option value="">All statuses</option>
                    <option value="draft">Draft</option>
                    <option value="in_review">In Review</option>
                    <option value="changes_requested">Changes Requested</option>
                    <option value="approved">Approved</option>
                    <option value="publishing">Publishing</option>
                    <option value="publishing_failed">Publishing Failed</option>
                    <option value="reconciliation_required">Reconciliation Required</option>
                    <option value="published">Published</option>
                    <option value="archived">Archived</option>
                  </select>
                </label>
                <button className="studio-button studio-button-primary" type="submit">Search</button>
              </form>
              {adminError ? <p className="studio-alert" role="alert">{adminError}</p> : null}
              {adminLoading ? <p className="studio-loading" role="status">Loading challenge records…</p> : null}
              {!adminLoading && !adminError && adminPage?.items.length === 0 ? (
                <p className="studio-empty">No challenges match these filters.</p>
              ) : null}
              {!adminLoading && adminPage && adminPage.items.length > 0 ? (
                <>
                  <div className="studio-table-wrap">
                    <table className="studio-admin-table">
                      <thead><tr><th scope="col">Challenge</th><th scope="col">Status</th><th scope="col">Category</th><th scope="col">Updated</th><th scope="col">CTFd ID</th></tr></thead>
                      <tbody>{adminPage.items.map((item) => (
                        <tr key={item.id}>
                          <td><Link href={`/challenge-management/drafts/${item.id}`}>{item.title}</Link><small>{item.short_description}</small></td>
                          <td><span className={`studio-status studio-status-${item.status}`}>{statusLabel(item.status)}</span></td>
                          <td>{item.category}</td>
                          <td>{new Date(item.updated_at).toLocaleString()}</td>
                          <td>{item.ctfd_challenge_id ?? "—"}</td>
                        </tr>
                      ))}</tbody>
                    </table>
                  </div>
                  <div className="studio-admin-pagination">
                    <span>{adminPage.total} challenge{adminPage.total === 1 ? "" : "s"}</span>
                    <div className="studio-actions">
                      <button className="studio-button studio-button-muted" type="button" disabled={adminPageNumber <= 1 || adminLoading} onClick={() => {
                        setAdminPage(null);
                        setAdminError("");
                        setAdminPageNumber((page) => page - 1);
                      }}>Previous</button>
                      <span>Page {adminPage.page} of {Math.max(1, Math.ceil(adminPage.total / adminPage.page_size))}</span>
                      <button className="studio-button studio-button-muted" type="button" disabled={adminPageNumber >= Math.ceil(adminPage.total / adminPage.page_size) || adminLoading} onClick={() => {
                        setAdminPage(null);
                        setAdminError("");
                        setAdminPageNumber((page) => page + 1);
                      }}>Next</button>
                    </div>
                  </div>
                </>
              ) : null}
            </section>
          ) : null}
          {!capabilities.can_author && !capabilities.can_review && !capabilities.can_publish ? (
            <p className="studio-alert" role="status">Your account does not have challenge workflow permissions.</p>
          ) : null}
          {capabilities.can_author ? (
            <section className="studio-section">
              <div className="studio-section-heading">
                <div><p className="studio-eyebrow">Workspace</p><h2>Your challenges</h2></div>
              </div>
              {drafts.length ? (
                <div className="studio-draft-grid">{drafts.map((draft) => <DraftCard key={draft.id} draft={draft} />)}</div>
              ) : <p className="studio-empty">No challenge drafts yet. Start with a learning objective and a safe, solvable task.</p>}
            </section>
          ) : null}
        </>
      ) : null}
    </PageFrame>
  );
}

function markdownPreview(markdown: string) {
  return <SafeMarkdown className="studio-markdown-preview" source={markdown || "Your sanitized Markdown preview will appear here."} />;
}

function listField(value: string): string[] {
  return value.split("\n").map((item) => item.trim()).filter(Boolean);
}

function initialValues(draft?: ChallengeDraft): EditorValues {
  return {
    title: draft?.title ?? "",
    short_description: draft?.short_description ?? "",
    category: draft?.category ?? categories[0],
    difficulty: draft?.difficulty ?? "beginner",
    description_markdown: draft?.description_markdown ?? "",
    learning_objectives: draft?.learning_objectives.join("\n") ?? "",
    prerequisites: draft?.prerequisites.join("\n") ?? "",
    point_value: String(draft?.point_value ?? 100),
    flag: "",
  };
}

export function DraftEditor({
  initialDraft,
  onSaved,
}: {
  initialDraft?: ChallengeDraft;
  onSaved?: (draft: ChallengeDraft) => void;
}) {
  const router = useRouter();
  const [values, setValues] = useState<EditorValues>(() => initialValues(initialDraft));
  const [files, setFiles] = useState<File[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const editable = !initialDraft || initialDraft.can_edit;

  function change(field: keyof EditorValues, value: string) {
    setValues((current) => ({ ...current, [field]: value }));
  }

  async function save(submitForReview: boolean) {
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const payload = {
        title: values.title,
        short_description: values.short_description,
        category: values.category,
        difficulty: values.difficulty,
        description_markdown: values.description_markdown,
        learning_objectives: listField(values.learning_objectives),
        prerequisites: listField(values.prerequisites),
        challenge_type: "standard",
        point_value: Number(values.point_value),
        ...(values.flag.trim() ? { flag: values.flag } : {}),
      };
      if (!initialDraft && !values.flag.trim()) {
        throw new Error("A flag is required when creating a challenge.");
      }
      const draft = initialDraft
        ? await apiRequest<ChallengeDraft>(`/challenge-management/drafts/${initialDraft.id}`, {
            method: "PATCH",
            body: JSON.stringify(payload),
          })
        : await apiRequest<ChallengeDraft>("/challenge-management/drafts", {
            method: "POST",
            body: JSON.stringify(payload),
          });
      onSaved?.(draft);
      for (const file of files) {
        const formData = new FormData();
        formData.append("file", file);
        await apiRequest(
          `/challenge-management/drafts/${draft.id}/attachments`,
          { method: "POST", body: formData },
        );
      }
      if (submitForReview) {
        const submitted = await apiRequest<ChallengeDraft>(
          `/challenge-management/drafts/${draft.id}/submit`,
          { method: "POST" },
        );
        onSaved?.(submitted);
        setNotice("Challenge submitted for independent review.");
      } else {
        setNotice("Draft saved.");
      }
      if (!initialDraft) {
        router.push(`/challenge-management/drafts/${draft.id}`);
      }
    } catch (reason) {
      setError(errorText(reason, "Could not save this challenge."));
    } finally {
      setBusy(false);
    }
  }

  if (!editable) {
    return <p className="studio-empty">This challenge is read-only in its current state.</p>;
  }

  return (
    <form className="studio-editor" onSubmit={(event) => { event.preventDefault(); void save(false); }}>
      {error ? <p className="studio-alert" role="alert">{error}</p> : null}
      {notice ? <p className="studio-success" role="status">{notice}</p> : null}
      <div className="studio-editor-grid">
        <label className="studio-field">Challenge title
          <input required minLength={3} maxLength={80} value={values.title} onChange={(event) => change("title", event.target.value)} />
        </label>
        <label className="studio-field">Short description
          <input required minLength={3} maxLength={500} value={values.short_description} onChange={(event) => change("short_description", event.target.value)} />
        </label>
        <label className="studio-field">Category
          <select value={values.category} onChange={(event) => change("category", event.target.value)}>
            {categories.map((category) => <option key={category}>{category}</option>)}
          </select>
        </label>
        <label className="studio-field">Difficulty
          <select value={values.difficulty} onChange={(event) => change("difficulty", event.target.value)}>
            {difficulties.map((difficulty) => <option key={difficulty} value={difficulty}>{difficulty}</option>)}
          </select>
        </label>
        <label className="studio-field">Point value
          <input type="number" required min={1} max={100000} value={values.point_value} onChange={(event) => change("point_value", event.target.value)} />
        </label>
        <label className="studio-field">CTFd challenge type
          <select value="standard" disabled><option value="standard">Standard</option></select>
          <small>Standard is enabled; other types require installed CTFd/plugin verification.</small>
        </label>
        <label className="studio-field studio-field-wide">Description · Markdown
          <textarea required minLength={10} maxLength={20000} rows={10} value={values.description_markdown} onChange={(event) => change("description_markdown", event.target.value)} />
          <small>Raw HTML and unsafe links are removed before publication.</small>
        </label>
        <div className="studio-field studio-field-wide">
          <span className="studio-label">Sanitized preview</span>
          {markdownPreview(values.description_markdown)}
        </div>
        <label className="studio-field studio-field-wide">Learning objectives · one per line
          <textarea required rows={3} value={values.learning_objectives} onChange={(event) => change("learning_objectives", event.target.value)} />
        </label>
        <label className="studio-field studio-field-wide">Prerequisites · one per line
          <textarea rows={3} value={values.prerequisites} onChange={(event) => change("prerequisites", event.target.value)} />
        </label>
        <label className="studio-field studio-field-wide">Expected flag
          <input type="password" autoComplete="new-password" maxLength={512} required={!initialDraft} value={values.flag} onChange={(event) => change("flag", event.target.value)} placeholder={initialDraft?.has_flag ? "Stored encrypted; leave blank to keep it" : "Enter expected flag"} />
          <small>Encrypted at rest; never returned by the API or shown again after saving.</small>
        </label>
        <label className="studio-field studio-field-wide">Attachments
          <input
            type="file"
            multiple
            accept=".pdf,.png,.jpg,.jpeg,.txt,.zip"
            onChange={(event) => setFiles(Array.from(event.target.files ?? []))}
          />
          <small>PDF, PNG, JPEG, TXT, or ZIP · up to five files, 10 MiB each and 25 MiB total.</small>
          {initialDraft?.attachments.map((attachment) => (
            <span className="studio-file-existing" key={attachment.id}>{attachment.original_filename} · {Math.ceil(attachment.size_bytes / 1024)} KiB</span>
          ))}
        </label>
      </div>
      <div className="studio-actions">
        <button className="studio-button studio-button-muted" type="submit" disabled={busy}>{busy ? "Saving…" : "Save draft"}</button>
        <button
          className="studio-button studio-button-primary"
          type="button"
          disabled={busy}
          onClick={() => void save(true)}
        >
          Save and submit for review
        </button>
      </div>
    </form>
  );
}

export function ReviewQueue() {
  const router = useRouter();
  const [drafts, setDrafts] = useState<ChallengeDraft[]>([]);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    apiRequest<ChallengeDraft[]>("/challenge-management/reviews")
      .then(setDrafts)
      .catch((reason: unknown) => {
        if (reason instanceof ApiError && reason.status === 401) {
          router.replace("/login?next=/challenge-management/review");
          return;
        }
        setError(errorText(reason, "Could not load the review queue."));
      })
      .finally(() => setLoading(false));
  }, [router]);

  return (
    <PageFrame>
      <PageHeader eyebrow="Independent review" title="Review queue" description="Review challenge quality, safety, solvability, and alignment with learning objectives." />
      {error ? <p className="studio-alert" role="alert">{error}</p> : null}
      {loading ? <p className="studio-loading" role="status">Loading submissions…</p> : null}
      {!loading && drafts.length === 0 ? <p className="studio-empty">The queue is clear.</p> : null}
      <div className="studio-draft-grid">{drafts.map((draft) => <DraftCard key={draft.id} draft={draft} />)}</div>
    </PageFrame>
  );
}

export function DraftWorkspace({ draftId }: { draftId: string }) {
  const router = useRouter();
  const [draft, setDraft] = useState<ChallengeDraft | null>(null);
  const [reviewComment, setReviewComment] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [verification, setVerification] = useState<CtfdVerification | null>(null);
  const [confirmArchive, setConfirmArchive] = useState(false);
  const [reconciliationId, setReconciliationId] = useState("");

  useEffect(() => {
    apiRequest<ChallengeDraft>(`/challenge-management/drafts/${draftId}`)
      .then(setDraft)
      .catch((reason: unknown) => {
        if (reason instanceof ApiError && reason.status === 401) {
          router.replace(`/login?next=/challenge-management/drafts/${draftId}`);
          return;
        }

        setError(
          reason instanceof ApiError && reason.status === 403
            ? "Access denied. Your account cannot view this challenge."
            : errorText(reason, "Could not load this challenge."),
        );
      });
  }, [draftId, router]);

  async function review(decision: Review["decision"]) {
    setBusy(true);
    setError("");
    try {
      const updated = await apiRequest<ChallengeDraft>(`/challenge-management/drafts/${draftId}/reviews`, {
        method: "POST",
        body: JSON.stringify({ decision, comment: reviewComment }),
      });
      setDraft(updated);
      setReviewComment("");
    } catch (reason) {
      setError(errorText(reason, "Could not save the review decision."));
    } finally {
      setBusy(false);
    }
  }

  async function publish() {
    if (!window.confirm("Publish this approved challenge to CTFd? It will become visible and scorable there.")) return;
    setBusy(true);
    setError("");
    try {
      setDraft(await apiRequest<ChallengeDraft>(`/challenge-management/drafts/${draftId}/publish`, { method: "POST" }));
    } catch (reason) {
      setError(errorText(reason, "CTFd publishing did not complete."));
      try {
        setDraft(await apiRequest<ChallengeDraft>(`/challenge-management/drafts/${draftId}`));
      } catch (refreshReason) {
        setError(`${errorText(reason, "CTFd publishing did not complete.")} ${errorText(refreshReason, "Challenge status could not be refreshed.")}`);
      }
    } finally {
      setBusy(false);
    }
  }

  async function retryPublish() {
    if (!window.confirm("Retry publishing this challenge against its existing CTFd challenge ID?")) return;
    setBusy(true);
    setError("");
    try {
      setDraft(await apiRequest<ChallengeDraft>(`/challenge-management/drafts/${draftId}/publish/retry`, { method: "POST" }));
    } catch (reason) {
      setError(errorText(reason, "CTFd publishing could not be retried."));
      try {
        setDraft(await apiRequest<ChallengeDraft>(`/challenge-management/drafts/${draftId}`));
      } catch (refreshReason) {
        setError(`${errorText(reason, "CTFd publishing could not be retried.")} ${errorText(refreshReason, "Challenge status could not be refreshed.")}`);
      }
    } finally {
      setBusy(false);
    }
  }

  async function recoverStalePublish() {
    if (!window.confirm("Mark this inactive publish attempt for recovery? An unknown CTFd creation will remain quarantined for manual reconciliation.")) return;
    setBusy(true);
    setError("");
    try {
      setDraft(await apiRequest<ChallengeDraft>(`/challenge-management/drafts/${draftId}/publish/recover-stale`, { method: "POST" }));
    } catch (reason) {
      setError(errorText(reason, "The publishing attempt could not be recovered."));
    } finally {
      setBusy(false);
    }
  }

  async function reconcilePublish() {
    const ctfdChallengeId = Number(reconciliationId);
    if (!Number.isSafeInteger(ctfdChallengeId) || ctfdChallengeId < 1) {
      setError("Enter a valid positive CTFd challenge ID.");
      return;
    }
    if (!window.confirm("Confirm that this is the unique matching CTFd challenge after checking its title, category, points, description, flags, and files?")) return;
    setBusy(true);
    setError("");
    try {
      setDraft(await apiRequest<ChallengeDraft>(`/challenge-management/drafts/${draftId}/publish/reconcile`, {
        method: "POST",
        body: JSON.stringify({ ctfd_challenge_id: ctfdChallengeId, confirm_unique_match: true }),
      }));
      setReconciliationId("");
    } catch (reason) {
      setError(errorText(reason, "CTFd reconciliation could not be completed."));
    } finally {
      setBusy(false);
    }
  }

  async function verifyCtfdStatus() {
    setBusy(true);
    setError("");
    try {
      setVerification(await apiRequest<CtfdVerification>(`/challenge-management/drafts/${draftId}/verify-ctfd`, { method: "POST" }));
    } catch (reason) {
      setError(errorText(reason, "CTFd status could not be verified."));
    } finally {
      setBusy(false);
    }
  }

  async function archive() {
    setBusy(true);
    setError("");
    try {
      setDraft(await apiRequest<ChallengeDraft>(`/challenge-management/drafts/${draftId}/archive`, { method: "POST" }));
      setConfirmArchive(false);
    } catch (reason) {
      setError(errorText(reason, "Could not archive this challenge."));
    } finally {
      setBusy(false);
    }
  }

  if (!draft) {
    return <PageFrame><PageHeader eyebrow="Challenge workspace" title="Challenge" description="Loading challenge details." />{error ? <p className="studio-alert" role="alert">{error}</p> : <p className="studio-loading" role="status">Loading challenge…</p>}</PageFrame>;
  }

  return (
    <PageFrame>
      <PageHeader eyebrow={`${draft.category} · ${draft.difficulty}`} title={draft.title} description={draft.short_description} />
      {error ? <p className="studio-alert" role="alert">{error}</p> : null}
      <section className="studio-detail-top">
        <span className={`studio-status studio-status-${draft.status}`}>{statusLabel(draft.status)}</span>
        <span>{draft.point_value} points</span>
        <span>{draft.challenge_type} CTFd challenge</span>
        <span>{draft.has_flag ? "Flag configured" : "Flag missing"}</span>
        {draft.publish_status !== "not_started" ? <span>Publish: {draft.publish_status}</span> : null}
        {draft.ctfd_challenge_id ? <span>CTFd ID {draft.ctfd_challenge_id}</span> : null}
      </section>
      {draft.can_edit ? (
        <section className="studio-section">
          <div className="studio-section-heading"><div><p className="studio-eyebrow">Authoring</p><h2>Edit challenge draft</h2></div></div>
          <DraftEditor initialDraft={draft} onSaved={setDraft} />
        </section>
      ) : (
        <section className="studio-section">
          <h2>Challenge description</h2>
          {markdownPreview(draft.description_markdown)}
          <div className="studio-objective-grid">
            <article><h3>Learning objectives</h3><ul>{draft.learning_objectives.map((item) => <li key={item}>{item}</li>)}</ul></article>
            <article><h3>Prerequisites</h3>{draft.prerequisites.length ? <ul>{draft.prerequisites.map((item) => <li key={item}>{item}</li>)}</ul> : <p>None listed.</p>}</article>
          </div>
          {draft.attachments.length ? (
            <div className="studio-attachments"><h3>Challenge files</h3>{draft.attachments.map((file) => (
              <a key={file.id} href={apiUrl(`/challenge-management/drafts/${draft.id}/attachments/${file.id}/download`)}>
                {file.original_filename} · {Math.ceil(file.size_bytes / 1024)} KiB
              </a>
            ))}</div>
          ) : null}
        </section>
      )}
      {draft.can_review && draft.status === "in_review" ? (
        <section className="studio-section">
          <div className="studio-section-heading"><div><p className="studio-eyebrow">Decision</p><h2>Independent review</h2></div></div>
          <label className="studio-field">Reviewer notes
            <textarea rows={4} maxLength={4000} value={reviewComment} onChange={(event) => setReviewComment(event.target.value)} placeholder="Explain any requested changes or rejection." />
          </label>
          <div className="studio-actions">
            <button type="button" className="studio-button studio-button-muted" disabled={busy || !reviewComment.trim()} onClick={() => void review("requested_changes")}>Request changes</button>
            <button type="button" className="studio-button studio-button-danger" disabled={busy || !reviewComment.trim()} onClick={() => void review("rejected")}>Reject</button>
            <button type="button" className="studio-button studio-button-primary" disabled={busy} onClick={() => void review("approved")}>Approve</button>
          </div>
          <p className="studio-help">A rejection is recorded as a rejected review decision and moves the draft to Changes Requested.</p>
        </section>
      ) : null}
      {draft.reviews.length ? (
        <section className="studio-section">
          <div className="studio-section-heading"><div><p className="studio-eyebrow">Audit trail</p><h2>Review history</h2></div></div>
          <div className="studio-review-list">{draft.reviews.map((item) => (
            <article key={item.id}>
              <div><strong>{item.decision.replaceAll("_", " ")}</strong><time>{new Date(item.created_at).toLocaleString()}</time></div>
              <p>{item.comment || "Approved without additional notes."}</p>
            </article>
          ))}</div>
        </section>
      ) : null}
      {draft.audit_events.length ? (
        <section className="studio-section">
          <div className="studio-section-heading"><div><p className="studio-eyebrow">Audit history</p><h2>Challenge activity</h2></div></div>
          <div className="studio-review-list">
            {draft.audit_events.map((event) => (
              <article key={event.id}>
                <div>
                  <strong>{event.event_type.replaceAll(".", " ").replaceAll("_", " ")}</strong>
                  <time>{new Date(event.created_at).toLocaleString()}</time>
                </div>
              </article>
            ))}
          </div>
        </section>
      ) : null}
      {(draft.can_publish && ["approved", "publishing", "publishing_failed", "reconciliation_required", "published"].includes(draft.status)) ? (
        <section className="studio-section">
          <div className="studio-section-heading"><div><p className="studio-eyebrow">CTFd publishing</p><h2>Publication status</h2></div></div>
          {draft.status === "publishing_failed" ? (
            <div className="studio-publish-failure" role="status">
              <strong>Publishing failed</strong>
              <p>{draft.can_retry_publish
                ? "The CTFd challenge ID is known. A retry will reuse that challenge and resume idempotently."
                : "CTFd did not confirm challenge creation. Reconcile this outcome in CTFd before retrying."}</p>
              {draft.publish_error_code ? <small>Reference: {draft.publish_error_code}</small> : null}
              {draft.can_retry_publish ? (
                <button className="studio-button studio-button-primary" type="button" disabled={busy} onClick={() => void retryPublish()}>
                  {busy ? "Retrying…" : "Retry publishing"}
                </button>
              ) : null}
            </div>
          ) : null}
          {draft.status === "publishing" ? <p className="studio-loading" role="status">A publishing operation is in progress. Retry and archive are disabled until its outcome is recorded.</p> : null}
          {draft.status === "publishing" ? (
            <div className="studio-publish-failure">
              <p>After five minutes without an updated attempt, a publisher may recover the operation. If CTFd creation is uncertain, recovery quarantines it; it never starts a replacement create.</p>
              {draft.can_recover_publish ? (
                <button className="studio-button studio-button-muted" type="button" disabled={busy} onClick={() => void recoverStalePublish()}>
                  {busy ? "Recovering…" : "Recover stale attempt"}
                </button>
              ) : null}
            </div>
          ) : null}
          {draft.status === "reconciliation_required" ? (
            <div className="studio-publish-failure" role="alert">
              <strong>Manual CTFd reconciliation required</strong>
              <p>Do not retry challenge creation. In the CTFd administrator interface, identify the single challenge created by this attempt. Compare its title, category, points, description, flags, and files. If you cannot establish one unique match, leave this record quarantined and escalate to an operator.</p>
              {draft.can_reconcile_publish ? (
                <form className="studio-admin-filters" onSubmit={(event) => {
                  event.preventDefault();
                  void reconcilePublish();
                }}>
                  <label className="studio-field">
                    Confirmed CTFd challenge ID
                    <input
                      type="number"
                      min="1"
                      step="1"
                      required
                      value={reconciliationId}
                      onChange={(event) => setReconciliationId(event.target.value)}
                    />
                  </label>
                  <button className="studio-button studio-button-primary" type="submit" disabled={busy || !reconciliationId}>
                    {busy ? "Verifying…" : "Verify and link challenge"}
                  </button>
                </form>
              ) : null}
            </div>
          ) : null}
          {draft.status === "approved" && draft.publish_status === "not_started" ? (
            <button className="studio-button studio-button-primary" type="button" disabled={busy} onClick={() => void publish()}>{busy ? "Publishing…" : "Publish to CTFd"}</button>
          ) : <p className="studio-help">{draft.publish_status === "published" ? "Published and visible in CTFd." : "Publishing has not been confirmed."}</p>}
          {draft.ctfd_challenge_id !== null ? (
            <div className="studio-ctfd-verification">
              <button className="studio-button studio-button-muted" type="button" disabled={busy} onClick={() => void verifyCtfdStatus()}>
                {busy ? "Checking CTFd…" : "Verify CTFd status"}
              </button>
              {verification ? (
                <p role="status">
                  CTFd reports <strong>{verification.state}</strong> · {verification.title} · {verification.category} · {verification.point_value} points.
                  <small> Verified {new Date(verification.verified_at).toLocaleString()}.</small>
                </p>
              ) : null}
            </div>
          ) : null}
          {draft.publish_attempts.length ? (
            <>
              <div className="studio-section-heading studio-history-heading">
                <div><p className="studio-eyebrow">Operational history</p><h2>Publishing attempts</h2></div>
              </div>
              <div className="studio-review-list">
                {draft.publish_attempts.map((attempt) => (
                  <article key={attempt.id}>
                    <div>
                      <strong>Attempt {attempt.attempt_number} · {attempt.outcome.replaceAll("_", " ")}</strong>
                      <time>{new Date(attempt.created_at).toLocaleString()}</time>
                    </div>
                    <p>
                      {attempt.error_code ? `Reference: ${attempt.error_code}` : "No error recorded."}
                      {attempt.ctfd_challenge_id ? ` · CTFd ID ${attempt.ctfd_challenge_id}` : ""}
                      {attempt.completed_at ? ` · Completed ${new Date(attempt.completed_at).toLocaleString()}` : ""}
                    </p>
                  </article>
                ))}
              </div>
            </>
          ) : null}
        </section>
      ) : null}
      {draft.can_publish && draft.status !== "archived" ? (
        <div className="studio-actions">
          {!confirmArchive ? (
            <button className="studio-button studio-button-danger" type="button" disabled={busy || draft.status === "publishing"} onClick={() => setConfirmArchive(true)}>Archive challenge</button>
          ) : (
            <section className="studio-archive-confirm" role="alertdialog" aria-labelledby="archive-title" aria-describedby="archive-description">
              <h2 id="archive-title">Archive this challenge?</h2>
              <p id="archive-description">
                This archives the TechGaule record. If published, TechGaule asks CTFd to hide it; it does not delete the CTFd challenge.
              </p>
              <div className="studio-actions">
                <button className="studio-button studio-button-muted" type="button" disabled={busy} onClick={() => setConfirmArchive(false)}>Cancel</button>
                <button className="studio-button studio-button-danger" type="button" disabled={busy} onClick={() => void archive()}>{busy ? "Archiving…" : "Confirm archive"}</button>
              </div>
            </section>
          )}
        </div>
      ) : null}
    </PageFrame>
  );
}

export function DraftRoute() {
  const params = useParams<{ draftId: string }>();
  return <DraftWorkspace draftId={params.draftId} />;
}
