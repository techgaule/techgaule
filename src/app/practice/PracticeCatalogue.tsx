"use client";

import Link from "next/link";
import { useEffect, useState, type FormEvent } from "react";
import { apiRequest } from "@/shared/api/client";
import type {
  Items,
  LabAuthorCapabilities,
  LabCategory,
  LabSummary,
} from "@/modules/practice/contracts";

type Filters = {
  search: string;
  category: string;
  difficulty: string;
  solved: string;
};

function errorText(reason: unknown): string {
  return reason instanceof Error ? reason.message : "Could not load Practice Labs.";
}

export default function PracticeCatalogue() {
  const [labs, setLabs] = useState<LabSummary[] | null>(null);
  const [categories, setCategories] = useState<LabCategory[]>([]);
  const [canAuthor, setCanAuthor] = useState(false);
  const [filters, setFilters] = useState<Filters>({
    search: "",
    category: "",
    difficulty: "",
    solved: "",
  });
  const [search, setSearch] = useState("");
  const [loadedFilterKey, setLoadedFilterKey] = useState<string | null>(null);
  const [loadError, setLoadError] = useState<{ key: string; message: string } | null>(null);
  const filterKey = JSON.stringify(filters);
  const loading = loadedFilterKey !== filterKey;
  const error = loadError?.key === filterKey ? loadError.message : "";

  useEffect(() => {
    let active = true;
    const params = new URLSearchParams();
    if (filters.search.trim()) params.set("search", filters.search.trim());
    if (filters.category) params.set("category", filters.category);
    if (filters.difficulty) params.set("difficulty", filters.difficulty);
    if (filters.solved) params.set("solved", filters.solved);
    const suffix = params.size ? `?${params.toString()}` : "";
    Promise.all([
      apiRequest<Items<LabSummary>>(`/labs${suffix}`),
      apiRequest<Items<LabCategory>>("/labs/categories"),
      apiRequest<LabAuthorCapabilities>("/labs/admin/capabilities"),
    ])
      .then(([labResult, categoryResult, capabilities]) => {
        if (!active) return;
        setLabs(labResult.items);
        setCategories(categoryResult.items);
        setCanAuthor(capabilities.can_author);
        setLoadError(null);
      })
      .catch((reason: unknown) => {
        if (active) setLoadError({ key: filterKey, message: errorText(reason) });
      })
      .finally(() => {
        if (active) setLoadedFilterKey(filterKey);
      });
    return () => {
      active = false;
    };
  }, [filters, filterKey]);

  function applyFilters(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setFilters((current) => ({ ...current, search }));
  }

  return (
    <main className="account-page practice-page">
      <div className="account-container">
        <header className="account-header practice-header">
          <div>
            <p className="eyebrow">Guided, content-only exercises</p>
            <h1>Practice Labs</h1>
            <p className="account-muted">
              Apply what you learn through structured instructions and checkpoints. Labs
              do not run commands or provide a hosted execution environment.
            </p>
          </div>
          <div className="practice-header-actions">
            <Link className="button button-secondary" href="/practice/my-progress">My progress</Link>
            {canAuthor ? <Link className="button button-primary" href="/admin/practice">Manage labs</Link> : null}
          </div>
        </header>

        <form className="practice-filters account-panel" onSubmit={applyFilters}>
          <label>
            <span>Search labs</span>
            <input
              value={search}
              onChange={(event) => setSearch(event.target.value)}
              placeholder="Search title or description"
            />
          </label>
          <label>
            <span>Category</span>
            <select
              value={filters.category}
              onChange={(event) => setFilters((current) => ({ ...current, category: event.target.value }))}
            >
              <option value="">All categories</option>
              {categories.map((category) => <option value={category.slug} key={category.id}>{category.name}</option>)}
            </select>
          </label>
          <label>
            <span>Difficulty</span>
            <select
              value={filters.difficulty}
              onChange={(event) => setFilters((current) => ({ ...current, difficulty: event.target.value }))}
            >
              <option value="">All levels</option>
              {["beginner", "easy", "medium", "hard"].map((difficulty) => (
                <option value={difficulty} key={difficulty}>{difficulty}</option>
              ))}
            </select>
          </label>
          <label>
            <span>Completion</span>
            <select
              value={filters.solved}
              onChange={(event) => setFilters((current) => ({ ...current, solved: event.target.value }))}
            >
              <option value="">All labs</option>
              <option value="unsolved">Unsolved</option>
              <option value="solved">Completed</option>
            </select>
          </label>
          <button className="button button-primary" type="submit">Search</button>
        </form>

        {error ? <p className="auth-alert auth-alert-error" role="alert">{error}</p> : null}
        {loading ? <p className="auth-loading" role="status">Loading Practice Labs…</p> : null}
        {!loading && !error && labs?.length === 0 ? (
          <section className="account-panel practice-empty">
            <h2>No published labs match these filters</h2>
            <p className="account-muted">
              Try a different search, or return to all labs. Learning paths and CTF challenges
              are available in their own sections.
            </p>
            <div className="practice-header-actions">
              <button
                className="button button-secondary"
                type="button"
                onClick={() => {
                  setSearch("");
                  setFilters({ search: "", category: "", difficulty: "", solved: "" });
                }}
              >
                Clear filters
              </button>
              <Link className="button button-primary" href="/learn">Explore learning paths</Link>
              <Link className="button button-secondary" href="/challenges">Open CTF Arena</Link>
            </div>
          </section>
        ) : null}
        {!loading && !error && labs?.length ? (
          <section className="practice-grid" aria-label="Practice lab catalogue">
            {labs.map((lab) => (
              <Link className="practice-card" href={`/practice/${encodeURIComponent(lab.slug)}`} key={lab.id}>
                <div className="practice-card-meta">
                  <span className="practice-category">{lab.category.name}</span>
                  {lab.is_completed ? <span className="practice-complete">Completed</span> : null}
                </div>
                <h2>{lab.title}</h2>
                <p>{lab.summary}</p>
                <div className="practice-card-footer">
                  <span className={`practice-difficulty practice-difficulty-${lab.difficulty}`}>{lab.difficulty}</span>
                  <span>{lab.estimated_minutes} min</span>
                  <span>{lab.has_in_progress_attempt ? "In progress" : `Version ${lab.version_number}`}</span>
                </div>
              </Link>
            ))}
          </section>
        ) : null}
      </div>
    </main>
  );
}
