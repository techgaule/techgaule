"use client";

import { useState } from "react";
import Link from "next/link";
import { Search } from "lucide-react";
import type { FormEvent } from "react";
import type { LearningPath } from "@/modules/academy/contracts";
import type { ChallengePage } from "@/modules/ctf/contracts";
import { ApiError, apiRequest } from "@/shared/api/client";

type SearchResult = {
  kind: "Learning path" | "CTF challenge";
  label: string;
  href: string;
};

type ItemsResponse<T> = { items: T[] };

function errorMessage(error: unknown): string {
  return error instanceof Error ? error.message : "Search is temporarily unavailable.";
}

export default function PlatformSearch() {
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<SearchResult[]>([]);
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  const [searching, setSearching] = useState(false);
  const [hasSearched, setHasSearched] = useState(false);

  async function search(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const term = query.trim();
    if (term.length < 2) {
      setError("Enter at least two characters to search.");
      setResults([]);
      setNotice("");
      setHasSearched(false);
      return;
    }

    setSearching(true);
    setError("");
    setNotice("");
    setHasSearched(false);
    const challengeParams = new URLSearchParams({ q: term, per_page: "5" });
    const [learningResult, challengeResult] = await Promise.allSettled([
      apiRequest<ItemsResponse<LearningPath>>("/users/me/learning-paths"),
      apiRequest<ChallengePage>(`/ctfd/challenges?${challengeParams.toString()}`),
    ]);

    const matches: SearchResult[] = [];
    if (learningResult.status === "fulfilled") {
      matches.push(
        ...learningResult.value.items
          .filter((path) => `${path.title} ${path.description} ${path.category}`.toLowerCase().includes(term.toLowerCase()))
          .slice(0, 5)
          .map((path) => ({
            kind: "Learning path" as const,
            label: path.title,
            href: `/learn/${path.id}`,
          })),
      );
    }
    if (challengeResult.status === "fulfilled") {
      matches.push(
        ...challengeResult.value.items.map((challenge) => ({
          kind: "CTF challenge" as const,
          label: challenge.name,
          href: `/challenges?q=${encodeURIComponent(term)}&challenge=${challenge.id}`,
        })),
      );
    }

    setResults(matches);
    setHasSearched(true);
    if (learningResult.status === "rejected" && challengeResult.status === "rejected") {
      setError(errorMessage(learningResult.reason));
    } else if (learningResult.status === "rejected" || challengeResult.status === "rejected") {
      const failed = learningResult.status === "rejected"
        ? learningResult.reason
        : challengeResult.status === "rejected" ? challengeResult.reason : null;
      const needsCtfAccountLink = challengeResult.status === "rejected"
        && challengeResult.reason instanceof ApiError
        && challengeResult.reason.status === 409;
      setNotice(
        needsCtfAccountLink
          ? "Link your CTF account from CTF Arena to include challenge results."
          : `Some results could not be searched. ${errorMessage(failed)}`,
      );
    }
    setSearching(false);
  }

  return (
    <div className="platform-search">
      <form className="platform-search-form" role="search" onSubmit={(event) => void search(event)}>
        <Search aria-hidden="true" />
        <label className="visually-hidden" htmlFor="platform-global-search">
          Search learning paths and CTF challenges
        </label>
        <input
          id="platform-global-search"
          type="search"
          value={query}
          onChange={(event) => setQuery(event.target.value)}
          placeholder="Search platform"
          maxLength={120}
        />
        <button type="submit" disabled={searching}>
          {searching ? "Searching…" : "Search"}
        </button>
      </form>
      {error || notice || hasSearched ? (
        <section className="platform-search-results" aria-live="polite" aria-label="Search results">
          {error ? <p className="auth-alert auth-alert-error" role="alert">{error}</p> : null}
          {notice ? <p className="platform-search-notice">{notice}</p> : null}
          {hasSearched && results.length === 0 && !error ? (
            <p className="account-muted">No matching learning paths or CTF challenges.</p>
          ) : null}
          {results.length ? (
            <ul>
              {results.map((result) => (
                <li key={`${result.kind}:${result.href}`}>
                  <Link href={result.href}>
                    <span>{result.label}</span>
                    <small>{result.kind}</small>
                  </Link>
                </li>
              ))}
            </ul>
          ) : null}
        </section>
      ) : null}
    </div>
  );
}
