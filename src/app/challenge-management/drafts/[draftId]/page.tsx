import { Suspense } from "react";
import { DraftRoute } from "../../ChallengeStudio";

export const instant = false;

export default function ChallengeDraftPage() {
  return (
    <Suspense fallback={<main className="account-page"><div className="account-container"><p className="auth-loading">Loading challenge…</p></div></main>}>
      <DraftRoute />
    </Suspense>
  );
}
