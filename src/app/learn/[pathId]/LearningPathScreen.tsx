"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { ApiError, apiRequest } from "@/shared/api/client";
import type { LearningPathDetail } from "@/modules/academy/contracts";

export default function LearningPathScreen({ pathId }: { pathId: string }) {
  const router = useRouter();
  const [detail, setDetail] = useState<LearningPathDetail | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    apiRequest<LearningPathDetail>(`/users/me/learning-paths/${pathId}`)
      .then(setDetail)
      .catch((reason: unknown) => {
        if (reason instanceof ApiError && reason.status === 401) {
          router.replace(`/login?next=/learn/${pathId}`);
          return;
        }
        setError(reason instanceof Error ? reason.message : "The learning path could not be loaded.");
      });
  }, [pathId, router]);

  return (
    <main className="account-page">
      <div className="account-container">
        <Link className="account-back-link" href="/learn">← All learning paths</Link>
        {error ? <p className="auth-alert auth-alert-error" role="alert">{error}</p> : null}
        {!detail && !error ? <p className="auth-loading" role="status">Loading your path…</p> : null}
        {detail ? <>
          <header className="account-header"><div><p className="eyebrow">{detail.path.category} · {detail.path.difficulty}</p><h1>{detail.path.title}</h1><p className="account-muted">{detail.path.description}</p></div></header>
          <section className="account-panel" aria-labelledby="module-list-title">
            <div className="account-panel-heading"><div><h2 id="module-list-title">Your modules</h2><p>Completed modules stay complete. Open a lesson to continue.</p></div></div>
            {detail.modules.length ? <ol className="academy-module-list">
              {detail.modules.map((module) => <li key={module.id}>
                <Link href={`/learn/${pathId}/${module.slug}`}>
                  <span className="academy-module-number">{module.position}</span>
                  <span><strong>{module.title}</strong><small>{module.completed ? "Completed" : "Ready to continue"}</small></span>
                  <span aria-hidden="true">{module.completed ? "✓" : "→"}</span>
                </Link>
              </li>)}
            </ol> : <p className="account-muted">This path has no published modules yet.</p>}
          </section>
        </> : null}
      </div>
    </main>
  );
}
