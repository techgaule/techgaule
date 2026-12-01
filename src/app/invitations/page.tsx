import { Suspense } from "react";
import InvitationWorkspace from "./InvitationWorkspace";

export default function InvitationsPage() {
  return (
    <Suspense fallback={<main className="account-page"><div className="account-container"><p className="auth-loading">Loading invitation…</p></div></main>}>
      <InvitationWorkspace />
    </Suspense>
  );
}
