"use client";

import { useEffect, useState, type ReactNode } from "react";
import { useRouter } from "next/navigation";
import { ApiError, apiRequest } from "@/shared/api/client";

export default function AuthGate({ children }: { children: ReactNode }) {
  const router = useRouter();
  const [state, setState] = useState<"checking" | "ready" | "unavailable">("checking");
  const [retry, setRetry] = useState(0);

  useEffect(() => {
    let active = true;
    apiRequest("/auth/me")
      .then(() => {
        if (active) setState("ready");
      })
      .catch((error: unknown) => {
        if (!active) return;
        if (error instanceof ApiError && error.status === 401) {
          const next = `${window.location.pathname}${window.location.search}`;
          router.replace(`/login?next=${encodeURIComponent(next)}`);
          return;
        }
        setState("unavailable");
      });
    return () => {
      active = false;
    };
  }, [retry, router]);

  if (state === "ready") return children;
  if (state === "unavailable") {
    return (
      <main className="container auth-shell">
        <section className="auth-card" role="alert">
          <h1>We could not verify your session</h1>
          <p>The account service is unavailable. Your private page stays hidden until we can verify your sign-in.</p>
          <button className="button button-primary" type="button" onClick={() => {
            setState("checking");
            setRetry((value) => value + 1);
          }}>
            Try again
          </button>
        </section>
      </main>
    );
  }
  return <p className="auth-loading" role="status">Checking your sign-in…</p>;
}
