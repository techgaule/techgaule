"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { ApiError, apiRequest } from "@/shared/api/client";
import type { LearningEnrollment, LearningPath } from "@/modules/academy/contracts";

type Items<T> = { items: T[] };

export default function LearningCatalogue() {
  const router = useRouter();
  const [paths, setPaths] = useState<LearningPath[]>([]);
  const [enrollments, setEnrollments] = useState<LearningEnrollment[]>([]);
  const [loading, setLoading] = useState(true);
  const [busyPath, setBusyPath] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    Promise.all([
      apiRequest<Items<LearningPath>>("/users/me/learning-paths"),
      apiRequest<Items<LearningEnrollment>>("/users/me/learning-enrollments"),
    ])
      .then(([available, active]) => {
        setPaths(available.items);
        setEnrollments(active.items);
      })
      .catch((reason: unknown) => {
        if (reason instanceof ApiError && reason.status === 401) {
          router.replace("/login?next=/learn");
          return;
        }
        setError(reason instanceof Error ? reason.message : "Learning paths could not be loaded.");
      })
      .finally(() => setLoading(false));
  }, [router]);

  async function start(path: LearningPath) {
    const enrollment = enrollments.find((item) => item.path.id === path.id);
    setBusyPath(path.id);
    setError("");
    try {
      if (!enrollment) {
        await apiRequest(`/users/me/learning-paths/${path.id}/enroll`, { method: "POST" });
      }
      router.push(
        enrollment?.next_module_slug
          ? `/learn/${path.id}/${enrollment.next_module_slug}`
          : `/learn/${path.id}`,
      );
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "This learning path could not be started.");
    } finally {
      setBusyPath("");
    }
  }

  return (
    <main className="account-page">
      <div className="account-container">
        <Link className="account-back-link" href="/dashboard">← Dashboard</Link>
        <header className="account-header">
          <div><p className="eyebrow">TechGaule Academy</p><h1>Learning paths</h1><p className="account-muted">Pick up where you left off or start a guided path.</p></div>
        </header>
        {error ? <p className="auth-alert auth-alert-error" role="alert">{error}</p> : null}
        {loading ? <p className="auth-loading" role="status">Loading learning paths…</p> : null}
        {!loading && paths.length === 0 ? <section className="account-panel"><p className="account-muted">There are no published learning paths yet.</p></section> : null}
        <div className="dashboard-path-grid">
          {paths.map((path) => {
            const enrollment = enrollments.find((item) => item.path.id === path.id);
            return (
              <article className="dashboard-path-card" key={path.id}>
                <span className="eyebrow">{path.category} · {path.difficulty}</span>
                <h2>{path.title}</h2>
                <p>{path.description}</p>
                {enrollment ? <p className="account-muted">{enrollment.completed_modules} of {enrollment.total_modules} modules · {enrollment.progress_percent}% complete</p> : null}
                <button className="button button-primary" type="button" disabled={busyPath !== ""} onClick={() => void start(path)}>
                  {busyPath === path.id
                    ? "Opening…"
                    : enrollment
                      ? enrollment.completed ? "Review path" : "Resume learning"
                      : "Start learning"}
                </button>
              </article>
            );
          })}
        </div>
      </div>
    </main>
  );
}
