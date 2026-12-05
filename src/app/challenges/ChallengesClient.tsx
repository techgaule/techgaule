"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { ApiError, apiRequest, apiUrl } from "@/shared/api/client";
import type { FormEvent } from "react";
import type {
  AttemptResult,
  ChallengeDetail,
  ChallengeHint,
  ChallengePage,
  ChallengeWalkthrough,
} from "@/modules/ctf/contracts";
import SafeMarkdown from "@/components/markdown/SafeMarkdown";

const PAGE_SIZE = 12;

type ChallengesClientProps = {
  initialQuery: string;
  initialChallengeId: number | null;
};

function attemptMessage(status: AttemptResult["status"]): string {
  switch (status) {
    case "correct":
      return "Correct flag. CTFd recorded your solve.";
    case "already_solved":
      return "This challenge is already solved for your CTFd account.";
    case "ratelimited":
      return "Too many attempts. The limit is five attempts per challenge per minute.";
    case "paused":
      return "Submissions are paused right now.";
    case "partial":
      return "The submission was partially accepted. Check CTFd for challenge-specific guidance.";
    case "incorrect":
      return "That flag was not accepted.";
    default:
      return "CTFd could not confirm the submission.";
  }
}

export default function ChallengesPage({
  initialQuery,
  initialChallengeId,
}: ChallengesClientProps) {
  const router = useRouter();
  const [catalogue, setCatalogue] = useState<ChallengePage | null>(null);
  const [search, setSearch] = useState(initialQuery);
  const [query, setQuery] = useState(initialQuery);
  const [category, setCategory] = useState("");
  const [difficulty, setDifficulty] = useState("");
  const [solveStatus, setSolveStatus] = useState<"all" | "solved" | "unsolved">("all");
  const [page, setPage] = useState(1);
  const [refresh, setRefresh] = useState(0);
  const [catalogueFailure, setCatalogueFailure] = useState<{
    key: string;
    status: number | null;
    message: string;
  } | null>(null);
  const [loadedCatalogueKey, setLoadedCatalogueKey] = useState("");

  const [selectedId, setSelectedId] = useState<number | null>(initialChallengeId);
  const [challenge, setChallenge] = useState<ChallengeDetail | null>(null);
  const [detailFailure, setDetailFailure] = useState<{ key: string; message: string } | null>(null);
  const [loadedDetailKey, setLoadedDetailKey] = useState("");
  const [detailRefresh, setDetailRefresh] = useState(0);
  const [flag, setFlag] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [attemptResult, setAttemptResult] = useState("");
  const [hintLoading, setHintLoading] = useState<number | null>(null);
  const [hintError, setHintError] = useState("");
  const [walkthrough, setWalkthrough] = useState<ChallengeWalkthrough | null>(null);
  const [walkthroughLoadingId, setWalkthroughLoadingId] = useState<number | null>(null);
  const [walkthroughError, setWalkthroughError] = useState<{
    challengeId: number;
    message: string;
  } | null>(null);

  useEffect(() => {
    const timeout = window.setTimeout(() => {
      setQuery(search.trim());
      setPage(1);
    }, 250);
    return () => window.clearTimeout(timeout);
  }, [search]);

  const params = new URLSearchParams({
    page: String(page),
    per_page: String(PAGE_SIZE),
  });
  if (query) params.set("q", query);
  if (category) params.set("category", category);
  if (difficulty) params.set("difficulty", difficulty);
  if (solveStatus !== "all") params.set("status", solveStatus);
  const catalogueQuery = params.toString();
  const catalogueKey = `${catalogueQuery}|${refresh}`;
  const loading = loadedCatalogueKey !== catalogueKey;
  const catalogueError = catalogueFailure?.key === catalogueKey
    ? catalogueFailure.message
    : "";
  const catalogueStatus = catalogueFailure?.key === catalogueKey
    ? catalogueFailure.status
    : null;

  useEffect(() => {
    let active = true;
    apiRequest<ChallengePage>(`/ctfd/challenges?${catalogueQuery}`)
      .then((response) => {
        if (active) {
          setCatalogue(response);
          setLoadedCatalogueKey(catalogueKey);
        }
      })
      .catch((reason: unknown) => {
        if (!active) return;
        if (reason instanceof ApiError && reason.status === 401) {
          router.replace("/login?next=/challenges");
          return;
        }
        setCatalogueFailure({
          key: catalogueKey,
          status: reason instanceof ApiError ? reason.status : null,
          message: reason instanceof Error ? reason.message : "Could not load challenges.",
        });
        setLoadedCatalogueKey(catalogueKey);
      });

    return () => {
      active = false;
    };
  }, [catalogueKey, catalogueQuery, router]);

  const detailKey = selectedId === null ? "" : `${selectedId}|${detailRefresh}`;
  const detailLoading = selectedId !== null && loadedDetailKey !== detailKey;
  const detailError = detailFailure?.key === detailKey ? detailFailure.message : "";
  useEffect(() => {
    if (selectedId === null) return;

    let active = true;
    apiRequest<ChallengeDetail>(`/ctfd/challenges/${selectedId}`)
      .then((response) => {
        if (active) {
          setChallenge(response);
          setLoadedDetailKey(detailKey);
        }
      })
      .catch((reason: unknown) => {
        if (!active) return;
        if (reason instanceof ApiError && reason.status === 401) {
          router.replace("/login?next=/challenges");
          return;
        }
        setDetailFailure({
          key: detailKey,
          message: reason instanceof Error ? reason.message : "Could not load this challenge.",
        });
        setLoadedDetailKey(detailKey);
      });

    return () => {
      active = false;
    };
  }, [detailKey, router, selectedId]);

  function toggleChallenge(challengeId: number) {
    const nextId = selectedId === challengeId ? null : challengeId;
    setSelectedId(nextId);
    setChallenge(null);
    setDetailFailure(null);
    setAttemptResult("");
    setHintError("");
    setWalkthrough(null);
    setWalkthroughError(null);
    setWalkthroughLoadingId(null);
  }

  async function revealWalkthrough(challengeId: number) {
    setWalkthroughLoadingId(challengeId);
    setWalkthroughError(null);
    try {
      const result = await apiRequest<ChallengeWalkthrough>(
        `/ctfd/challenges/${challengeId}/walkthrough`,
      );
      setWalkthrough(result);
    } catch (reason) {
      setWalkthroughError({
        challengeId,
        message: reason instanceof Error ? reason.message : "The walkthrough could not be loaded.",
      });
    } finally {
      setWalkthroughLoadingId((current) => current === challengeId ? null : current);
    }
  }

  async function submitFlag(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (selectedId === null || !flag.trim()) return;
    setSubmitting(true);
    setAttemptResult("");
    try {
      const result = await apiRequest<AttemptResult>("/ctfd/challenges/attempt", {
        method: "POST",
        body: JSON.stringify({ challenge_id: selectedId, submission: flag }),
      });
      setFlag("");
      setAttemptResult(attemptMessage(result.status));
      if (result.status === "correct" || result.status === "already_solved") {
        setChallenge((current) => current ? { ...current, solved_by_me: true } : current);
        void revealWalkthrough(selectedId);
      }
      setRefresh((value) => value + 1);
      setDetailRefresh((value) => value + 1);
    } catch (reason) {
      setAttemptResult(
        reason instanceof ApiError && reason.status === 429
          ? "Attempt limit reached: five submissions per challenge per minute."
          : reason instanceof Error ? reason.message : "Submission failed.",
      );
    } finally {
      setSubmitting(false);
    }
  }

  async function unlockHint(hint: ChallengeHint) {
    if (selectedId === null) return;
    if (
      hint.cost > 0
      && !window.confirm(`Unlock this hint for ${hint.cost} points? CTFd will charge your account.`)
    ) {
      return;
    }
    setHintLoading(hint.id);
    setHintError("");
    try {
      const unlocked = await apiRequest<{
        id: number;
        title: string;
        cost: number;
        content: string;
      }>(`/ctfd/challenges/${selectedId}/hints/${hint.id}/unlock`, {
        method: "POST",
        body: JSON.stringify({}),
      });
      setChallenge((current) => current && ({
        ...current,
        hints: current.hints.map((item) =>
          item.id === hint.id ? { ...item, content: unlocked.content } : item,
        ),
      }));
    } catch (reason) {
      setHintError(reason instanceof Error ? reason.message : "Could not unlock this hint.");
    } finally {
      setHintLoading(null);
    }
  }

  const needsCtfLink = catalogueStatus === 409;
  const orderedHints = challenge
    ? [...challenge.hints].sort((left, right) => left.id - right.id)
    : [];

  return (
    <main className="account-page">
      <div className="account-container">
        <Link href="/dashboard" className="account-back-link">← Dashboard</Link>
        <header className="account-header">
          <div>
            <p className="eyebrow">CTFd practice</p>
            <h1>Challenges</h1>
            <p className="account-muted">
              Challenge visibility, attempts, hints, and scoring are managed by CTFd.
            </p>
          </div>
          <Link className="button button-secondary" href="/ctf">CTF account and team</Link>
        </header>

        {catalogueError ? (
          <section className="account-panel" role="alert">
            <p className="auth-alert auth-alert-error">{catalogueError}</p>
            {needsCtfLink ? (
              <p><Link className="path-link" href="/ctf">Open CTF practice to link your CTFd account →</Link></p>
            ) : null}
            {catalogueStatus === 503 ? (
              <p className="account-muted">The challenge service is unavailable. Try again shortly.</p>
            ) : null}
          </section>
        ) : null}

        {!catalogueError ? (
          <section className="account-panel" aria-label="Challenge catalogue">
            <div className="ctf-filters">
              <label className="auth-field">
                Search
                <input
                  type="search"
                  value={search}
                  onChange={(event) => setSearch(event.target.value)}
                  placeholder="Search challenges"
                  maxLength={120}
                />
              </label>
              <label className="auth-field">
                Category
                <select
                  value={category}
                  onChange={(event) => {
                    setCategory(event.target.value);
                    setPage(1);
                  }}
                >
                  <option value="">All categories</option>
                  {catalogue?.categories.map((value) => (
                    <option key={value} value={value}>{value}</option>
                  ))}
                </select>
              </label>
              <label className="auth-field">
                Difficulty
                <select
                  value={difficulty}
                  onChange={(event) => {
                    setDifficulty(event.target.value);
                    setPage(1);
                  }}
                >
                  <option value="">All difficulties</option>
                  {catalogue?.difficulties.map((value) => (
                    <option key={value} value={value.toLowerCase()}>{value === "Unrated" ? "Not provided" : value}</option>
                  ))}
                </select>
              </label>
              <label className="auth-field">
                Status
                <select
                  value={solveStatus}
                  onChange={(event) => {
                    const selected = event.target.value;
                    if (selected === "all" || selected === "solved" || selected === "unsolved") {
                      setSolveStatus(selected);
                    }
                    setPage(1);
                  }}
                >
                  <option value="all">All challenges</option>
                  <option value="solved">Solved</option>
                  <option value="unsolved">Unsolved</option>
                </select>
              </label>
            </div>

            {loading ? <p className="auth-loading" role="status">Loading challenges…</p> : null}
            {!loading && catalogue?.items.length === 0 ? (
              <p className="account-muted">No challenges match these filters.</p>
            ) : null}
            {!loading && catalogue && catalogue.items.length > 0 ? (
              <div className="challenge-grid">
                {catalogue.items.map((item) => (
                  <article className="challenge-card" key={item.id}>
                    <div className="challenge-topline">
                      <span className="challenge-category">{item.category || "Uncategorized"}</span>
                      <span className="preview-pill">{item.solved_by_me ? "Solved" : item.type}</span>
                    </div>
                    <h2>{item.name}</h2>
                    <div className="challenge-meta">
                      {item.difficulty ? (
                        <span className={`difficulty difficulty-${item.difficulty.toLowerCase()}`}>
                          <span className="difficulty-dot" aria-hidden="true" />
                          {item.difficulty}
                        </span>
                      ) : <span className="account-muted">Difficulty not provided</span>}
                      <span className="meta-separator" aria-hidden="true" />
                      <span>{item.solves ?? "—"} solves</span>
                    </div>
                    <div className="challenge-footer">
                      <span className="challenge-points">{item.value} points</span>
                      <button
                        className="path-link"
                        type="button"
                        aria-expanded={selectedId === item.id}
                        onClick={() => toggleChallenge(item.id)}
                      >
                        {selectedId === item.id ? "Close" : "View challenge"}
                      </button>
                    </div>
                  </article>
                ))}
              </div>
            ) : null}

            {catalogue && catalogue.pages > 1 ? (
              <nav className="ctf-pagination" aria-label="Challenge pages">
                <button
                  className="button button-secondary"
                  type="button"
                  disabled={page <= 1 || loading}
                  onClick={() => setPage((value) => Math.max(1, value - 1))}
                >
                  Previous
                </button>
                <span>Page {page} of {catalogue.pages} · {catalogue.total} challenges</span>
                <button
                  className="button button-secondary"
                  type="button"
                  disabled={page >= catalogue.pages || loading}
                  onClick={() => setPage((value) => Math.min(catalogue.pages, value + 1))}
                >
                  Next
                </button>
              </nav>
            ) : null}
          </section>
        ) : null}

        {selectedId !== null ? (
          <section className="account-panel" aria-labelledby="selected-challenge-title">
            {detailLoading ? <p className="auth-loading" role="status">Loading challenge details…</p> : null}
            {detailError ? <p className="auth-alert auth-alert-error" role="alert">{detailError}</p> : null}
            {challenge && !detailLoading ? (
              <>
                <div className="account-panel-heading">
                  <div>
                    <p className="eyebrow">{challenge.category || "Challenge"}</p>
                    <h2 id="selected-challenge-title">{challenge.name}</h2>
                    <p>{challenge.value} points · {challenge.attempts ?? 0} attempts</p>
                  </div>
                </div>
                <SafeMarkdown
                  className="ctf-description"
                  source={challenge.description || "No description provided."}
                />

                {challenge.files.length > 0 ? (
                  <div className="ctf-detail-block">
                    <h3>Attachments</h3>
                    <p className="account-muted">
                      Downloads are limited to 50 MiB per file.
                    </p>
                    <ul>
                      {challenge.files.map((file) => (
                        <li key={file.index}>
                          <a
                            className="path-link"
                            href={apiUrl(`/ctfd/challenges/${challenge.id}/files/${file.index}`)}
                          >
                            {file.name}
                          </a>
                        </li>
                      ))}
                    </ul>
                  </div>
                ) : null}

                {challenge.hints.length > 0 ? (
                  <div className="ctf-detail-block">
                    <h3>Hints</h3>
                    <ul className="ctf-hint-list">
                      {orderedHints.map((hint, index) => {
                        const previousHintLocked = orderedHints
                          .slice(0, index)
                          .some((previousHint) => previousHint.content === null);
                        return (
                          <li className="ctf-hint" key={hint.id}>
                            <strong>{hint.title}</strong>
                            {hint.content !== null ? (
                              <p>{hint.content}</p>
                            ) : (
                              <button
                                className="button button-secondary"
                                type="button"
                                disabled={hintLoading === hint.id || previousHintLocked}
                                onClick={() => void unlockHint(hint)}
                              >
                                {hintLoading === hint.id
                                  ? "Unlocking…"
                                  : previousHintLocked
                                    ? "Unlock the previous hint first"
                                    : hint.cost > 0 ? `Unlock for ${hint.cost} points` : "Reveal hint"}
                              </button>
                            )}
                          </li>
                        );
                      })}
                    </ul>
                    {hintError ? <p className="auth-alert auth-alert-error" role="alert">{hintError}</p> : null}
                  </div>
                ) : null}

                <form className="ctf-submit-form" onSubmit={(event) => void submitFlag(event)}>
                  <label className="auth-field">
                    Flag
                    <input
                      type="text"
                      autoComplete="off"
                      maxLength={4096}
                      value={flag}
                      onChange={(event) => setFlag(event.target.value)}
                      placeholder="TechGaule{...}"
                    />
                    <small>Expected flag format: <code>TechGaule&#123;...&#125;</code></small>
                  </label>
                  <button className="button button-primary" type="submit" disabled={submitting || !flag.trim()}>
                    {submitting ? "Submitting…" : "Submit flag"}
                  </button>
                </form>
                {attemptResult ? <p className="ctf-attempt-result" role="status">{attemptResult}</p> : null}
                {challenge.solved_by_me ? (
                  <div className="ctf-detail-block">
                    {walkthrough?.challenge_id === challenge.id ? (
                      <>
                        <h3>Solution walkthrough</h3>
                        <SafeMarkdown className="ctf-description" source={walkthrough.markdown} />
                      </>
                    ) : (
                      <button
                        className="button button-secondary"
                        type="button"
                        disabled={walkthroughLoadingId === challenge.id}
                        onClick={() => void revealWalkthrough(challenge.id)}
                      >
                        {walkthroughLoadingId === challenge.id ? "Loading walkthrough…" : "Reveal walkthrough"}
                      </button>
                    )}
                    {walkthroughError?.challengeId === challenge.id ? (
                      <p className="auth-alert auth-alert-error" role="alert">{walkthroughError.message}</p>
                    ) : null}
                  </div>
                ) : (
                  <p className="account-muted">Solve the challenge to unlock its walkthrough.</p>
                )}
              </>
            ) : null}
          </section>
        ) : null}
      </div>
    </main>
  );
}
