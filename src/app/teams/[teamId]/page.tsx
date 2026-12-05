          import { Suspense } from "react";
import TeamWorkspace from "./TeamWorkspace";

export const instant = false;

export default function TeamPage() {
  return (
    <Suspense fallback={<main className="account-page"><div className="account-container"><p className="auth-loading">Loading team…</p></div></main>}>
      <TeamWorkspace />
    </Suspense>
  );
}
