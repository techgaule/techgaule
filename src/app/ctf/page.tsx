"use client";

import { FormEvent, useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { ApiError, ApiUser, apiRequest } from "@/lib/api";

type CtfdTeam = {
  id: string;
  label: string;
  role: string;
};

type TeamOptions = {
  teams: CtfdTeam[];
  selected_team_id: string | null;
  personal_selected: boolean;
};

type Handoff = {
  post_url: string;
  token: string;
  expires_at: string;
};

export default function CtfPage() {
  const router = useRouter();
  const [user, setUser] = useState<ApiUser | null>(null);
  const [teams, setTeams] = useState<CtfdTeam[]>([]);
  const [selectedTeamId, setSelectedTeamId] = useState("");
  const [personalSelected, setPersonalSelected] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    Promise.all([
      apiRequest<ApiUser>("/auth/me"),
      apiRequest<TeamOptions>("/ctfd/teams"),
    ])
      .then(([currentUser, options]) => {
        setUser(currentUser);
        setTeams(options.teams);
        setSelectedTeamId(options.selected_team_id || "");
        setPersonalSelected(options.personal_selected);
      })
      .catch((reason: unknown) => {
        if (reason instanceof ApiError && reason.status === 401) {
          router.replace("/login?next=/ctf");
          return;
        }
        setError(reason instanceof Error ? reason.message : "Could not load CTF practice.");
      });
  }, [router]);

  async function launch(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      const handoff = await apiRequest<Handoff>("/ctfd/handoff", {
        method: "POST",
        body: JSON.stringify({ team_id: personalSelected ? null : selectedTeamId }),
      });
      const configuredUrl = process.env.NEXT_PUBLIC_CTFD_URL?.trim();
      if (!configuredUrl) {
        throw new Error("CTFd is not configured for this website.");
      }

      const target = new URL(handoff.post_url);
      const configured = new URL(configuredUrl);
      const expectedPath = `${configured.pathname.replace(/\/+$/, "")}/plugins/techgaule/sso`;
      if (
        target.origin !== configured.origin
        || target.pathname !== expectedPath
        || target.search
        || target.hash
        || target.username
        || target.password
      ) {
        throw new Error("The CTF sign-in destination is invalid.");
      }

      const form = document.createElement("form");
      form.method = "POST";
      form.action = target.href;
      const tokenInput = document.createElement("input");
      tokenInput.type = "hidden";
      tokenInput.name = "token";
      tokenInput.value = handoff.token;
      form.appendChild(tokenInput);
      document.body.appendChild(form);
      form.submit();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not open CTF practice.");
      setBusy(false);
    }
  }

  if (!user && !error) {
    return (
      <main className="account-page">
        <div className="account-container">
          <p className="auth-loading" role="status">Loading CTF practice…</p>
        </div>
      </main>
    );
  }

  return (
    <main className="account-page">
      <div className="account-container">
        <Link href="/dashboard" className="account-back-link">← Dashboard</Link>
        <header className="account-header">
          <div>
            <p className="eyebrow">Integrated CTFd</p>
            <h1>CTF Practice</h1>
            <p className="account-muted">
              Continue as {user?.username ?? "a TechGaule learner"} in the shared TechGaule CTF environment.
            </p>
          </div>
        </header>
        {error ? <p className="auth-alert auth-alert-error" role="alert">{error}</p> : null}
        <section className="account-panel">
          <div className="account-panel-heading">
            <div>
              <h2>Choose your CTFd team</h2>
              <p>Your TechGaule account will be linked by a stable internal identity, not by email matching.</p>
            </div>
          </div>
          <form className="account-form" onSubmit={(event) => void launch(event)}>
            <label className="auth-field" htmlFor="ctfd-team">
              CTFd participation
              <select
                id="ctfd-team"
                value={personalSelected ? "" : selectedTeamId}
                onChange={(event) => {
                  setSelectedTeamId(event.target.value);
                  setPersonalSelected(event.target.value === "");
                }}
                disabled={busy}
              >
                <option value="">Individual practice</option>
                {teams.map((team) => (
                  <option value={team.id} key={team.id}>
                    {team.label} ({team.role})
                  </option>
                ))}
              </select>
            </label>
            <p className="account-muted">
              CTFd scores are shared within the selected CTFd team. Once you have entered CTFd, changing teams is blocked to protect existing scores; an administrator must review any required change.
            </p>
            <p className="account-muted">
              This deployment runs one shared practice instance and one global event. Private organization events are not enabled.
            </p>
            <button className="button button-primary" type="submit" disabled={busy || (!personalSelected && !selectedTeamId)}>
              {busy ? "Connecting…" : "Continue to CTFd"}
            </button>
          </form>
        </section>
      </div>
    </main>
  );
}
