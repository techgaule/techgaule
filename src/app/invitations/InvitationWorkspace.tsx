"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { ApiError, apiRequest } from "@/shared/api/client";

const INVITATION_TYPE_KEY = "techgaule.pending-invitation.type";
const INVITATION_TOKEN_KEY = "techgaule.pending-invitation.token";

export default function InvitationWorkspace() {
  const router = useRouter();
  const [type, setType] = useState("organization");
  const [token, setToken] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    const fragment = new URLSearchParams(window.location.hash.slice(1));
    const fragmentToken = fragment.get("token");
    const fragmentType = fragment.get("type") === "team" ? "team" : "organization";
    void Promise.resolve().then(() => {
      if (fragmentToken) {
        sessionStorage.setItem(INVITATION_TYPE_KEY, fragmentType);
        sessionStorage.setItem(INVITATION_TOKEN_KEY, fragmentToken);
        window.history.replaceState(
          null,
          "",
          `${window.location.pathname}${window.location.search}`,
        );
        setType(fragmentType);
        setToken(fragmentToken);
        return;
      }
      const savedType = sessionStorage.getItem(INVITATION_TYPE_KEY);
      setType(savedType === "team" ? "team" : "organization");
      setToken(sessionStorage.getItem(INVITATION_TOKEN_KEY) || "");
    });
  }, []);

  async function respond(action: "accept" | "reject") {
    setBusy(true);
    setError("");
    setNotice("");
    sessionStorage.setItem(INVITATION_TYPE_KEY, type);
    sessionStorage.setItem(INVITATION_TOKEN_KEY, token);
    const endpoint = type === "team" ? `/team-invitations/${action}` : `/invitations/${action}`;
    try {
      await apiRequest(endpoint, { method: "POST", body: JSON.stringify({ token }) });
      setNotice(action === "accept" ? "Invitation accepted." : "Invitation declined.");
      sessionStorage.removeItem(INVITATION_TYPE_KEY);
      sessionStorage.removeItem(INVITATION_TOKEN_KEY);
      window.history.replaceState(null, "", window.location.pathname);
    } catch (reason) {
      if (reason instanceof ApiError && reason.status === 401) {
        router.replace("/login?next=%2Finvitations");
      } else {
        if (reason instanceof ApiError && reason.status === 400) {
          sessionStorage.removeItem(INVITATION_TYPE_KEY);
          sessionStorage.removeItem(INVITATION_TOKEN_KEY);
        }
        setError(reason instanceof Error ? reason.message : "Could not process invitation.");
      }
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="account-page">
      <div className="auth-content">
        <section className="auth-card">
          <div className="auth-card-heading">
            <p className="eyebrow">Community invitation</p>
            <h1>Review invitation</h1>
            <p>Sign in with the verified email address that received this invitation.</p>
          </div>
          {error ? <p className="auth-alert auth-alert-error" role="alert">{error}</p> : null}
          {notice ? <p className="auth-alert auth-alert-success" role="status">{notice}</p> : null}
          <form className="auth-form" onSubmit={(event) => { event.preventDefault(); void respond("accept"); }}>
            <label className="auth-field">Invitation type
              <select value={type} onChange={(event) => setType(event.target.value)}>
                <option value="organization">Organization</option>
                <option value="team">Team</option>
              </select>
            </label>
            <label className="auth-field">Invitation token
              <input required minLength={32} maxLength={200} value={token} onChange={(event) => setToken(event.target.value)} autoComplete="off" />
            </label>
            <button className="button button-primary auth-submit" type="submit" disabled={busy}>Accept invitation</button>
            <button className="button button-secondary auth-submit" type="button" disabled={busy || !token} onClick={() => void respond("reject")}>Decline invitation</button>
          </form>
          <p className="auth-card-footer"><Link href="/dashboard">Return to dashboard</Link></p>
        </section>
      </div>
    </main>
  );
}
