import { Suspense } from "react";
import OrganizationWorkspace from "./OrganizationWorkspace";

export default function OrganizationPage() {
  return (
    <Suspense fallback={<main className="account-page"><div className="account-container"><p className="auth-loading">Loading organization…</p></div></main>}>
      <OrganizationWorkspace />
    </Suspense>
  );
}
