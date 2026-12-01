"use client";

import { FormEvent, useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { ApiError, apiRequest } from "@/lib/api";

type Team = {
  id: string;
  organization_id: string;
  name: string;
  slug: string;
  description: string;
  visibility: "public" | "private";
  max_members: number;
  captain: { username: string; full_name: string | null } | null;
};

type TeamMember = {
  id: string;
  username: string;
  full_name: string;
  role: "captain" | "member";
  joined_at: string | null;
};

type TeamInvitation = { id: string; email: string; status: string; expires_at: string };
type TeamDashboard = { active_members: number };

export default function TeamWorkspace() {
  const { teamId } = useParams<{ teamId: string }>();
  const router = useRouter();
  const [team, setTeam] = useState<Team | null>(null);
  const [members, setMembers] = useState<TeamMember[]>([]);
  const [invitations, setInvitations] = useState<TeamInvitation[]>([]);
  const [username, setUsername] = useState("");
  const [organizationRole, setOrganizationRole] = useState("");
  const [activeMembers, setActiveMembers] = useState(0);
  const [invitee, setInvitee] = useState("");
  const [developmentToken, setDevelopmentToken] = useState("");
  const [editName, setEditName] = useState("");
  const [editDescription, setEditDescription] = useState("");
  const [editVisibility, setEditVisibility] = useState<"public" | "private">("private");
  const [maxMembers, setMaxMembers] = useState(50);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      const current = await apiRequest<Team>(`/teams/${teamId}`);
      const [memberResult, account, organization, dashboard] = await Promise.all([
        apiRequest<{ items: TeamMember[] }>(`/teams/${teamId}/members`),
        apiRequest<{ username: string }>("/auth/me"),
        apiRequest<{ role: string }>(`/organizations/${current.organization_id}`),
        apiRequest<TeamDashboard>(`/teams/${teamId}/dashboard`),
      ]);
      setTeam(current);
      setEditName(current.name);
      setEditDescription(current.description);
      setEditVisibility(current.visibility);
      setMaxMembers(current.max_members);
      setMembers(memberResult.items);
      setUsername(account.username);
      setOrganizationRole(organization.role);
      setActiveMembers(dashboard.active_members);
      const currentRole = memberResult.items.find((member) => member.username === account.username)?.role;
      if (currentRole === "captain" || ["owner", "admin", "event_manager"].includes(organization.role)) {
        const invitationResult = await apiRequest<{ items: TeamInvitation[] }>(`/teams/${teamId}/invitations`);
        setInvitations(invitationResult.items);
      } else {
        setInvitations([]);
      }
    } catch (reason) {
      if (reason instanceof ApiError && reason.status === 401) {
        router.replace(`/login?next=/teams/${teamId}`);
      } else {
        setError(reason instanceof Error ? reason.message : "Could not load this team.");
      }
    }
  }, [router, teamId]);

  useEffect(() => {
    void Promise.resolve().then(load);
  }, [load]);

  async function joinOrLeave(action: "join" | "leave") {
    setBusy(true);
    setError("");
    setNotice("");
    try {
      await apiRequest(`/teams/${teamId}/${action}`, { method: "POST" });
      setNotice(action === "join" ? "You joined the team." : "You left the team.");
      await load();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : `Could not ${action} this team.`);
    } finally {
      setBusy(false);
    }
  }

  async function inviteMember(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const result = await apiRequest<{ development_token?: string }>(`/teams/${teamId}/invitations`, {
        method: "POST",
        body: JSON.stringify({ email_or_username: invitee }),
      });
      setInvitee("");
      setDevelopmentToken(result.development_token || "");
      setNotice(result.development_token ? "Team invitation created. Share this development-only token with the invited user." : "Team invitation created and sent through configured email.");
      await load();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not invite this member.");
    } finally {
      setBusy(false);
    }
  }

  async function updateTeam(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      await apiRequest(`/teams/${teamId}`, {
        method: "PATCH",
        body: JSON.stringify({
          name: editName,
          description: editDescription,
          visibility: editVisibility,
          max_members: maxMembers,
        }),
      });
      setNotice("Team settings saved.");
      await load();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not update team settings.");
    } finally {
      setBusy(false);
    }
  }

  async function archiveTeam() {
    const currentTeam = team;
    if (!currentTeam) return;
    if (!window.confirm("Archive this team? Members will lose access.")) return;
    setBusy(true);
    setError("");
    try {
      await apiRequest(`/teams/${teamId}`, { method: "DELETE" });
      router.replace(`/organizations/${currentTeam.organization_id}`);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not archive team.");
      setBusy(false);
    }
  }

  async function updateMember(memberId: string, changes: { role?: string; status?: string }) {
    setBusy(true);
    setError("");
    try {
      await apiRequest(`/teams/${teamId}/members/${memberId}`, {
        method: "PATCH",
        body: JSON.stringify(changes),
      });
      setNotice("Team membership updated.");
      await load();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not update team membership.");
    } finally {
      setBusy(false);
    }
  }

  async function revokeInvitation(invitationId: string) {
    setBusy(true);
    setError("");
    try {
      await apiRequest(`/teams/${teamId}/invitations/${invitationId}`, { method: "DELETE" });
      await load();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not revoke team invitation.");
    } finally {
      setBusy(false);
    }
  }

  if (!team) {
    return <main className="account-page"><div className="account-container"><p className="auth-loading" role="status">Loading team…</p>{error ? <p className="auth-alert auth-alert-error" role="alert">{error}</p> : null}</div></main>;
  }

  const activeRole = members.find((member) => member.username === username)?.role;
  const canManageTeam = activeRole === "captain" || ["owner", "admin", "event_manager"].includes(organizationRole);

  return (
    <main className="account-page">
      <div className="account-container">
        <Link href={`/organizations/${team.organization_id}`} className="account-back-link">← Organization</Link>
        <header className="account-header">
          <div>
            <p className="eyebrow">{team.visibility} team</p>
            <h1>{team.name}</h1>
            <p className="account-muted">{team.description || "Team workspace and member management."}</p>
          </div>
          <Link className="button button-secondary" href="/dashboard">Dashboard</Link>
        </header>
        {error ? <p className="auth-alert auth-alert-error" role="alert">{error}</p> : null}
        {notice ? <p className="auth-alert auth-alert-success" role="status">{notice}</p> : null}

        <section className="account-panel">
          <div className="account-panel-heading"><div><h2>Team members</h2><p>{activeMembers} of {team.max_members} members · Captain: {team.captain?.full_name || team.captain?.username || "Not assigned"}</p></div></div>
          <div className="account-list">
            {members.map((member) => (
              <article className="dashboard-learning-row" key={member.id}>
                <div><strong>{member.full_name || member.username}</strong><p>@{member.username} · {member.role}</p></div>
                <div className="account-row-actions">
                  {activeRole === "captain" && member.username !== username && member.role !== "captain" ? (
                    <button className="button button-secondary" type="button" disabled={busy} onClick={() => void updateMember(member.id, { role: "captain" })}>Transfer captaincy</button>
                  ) : null}
                  {canManageTeam && member.username !== username && member.role !== "captain" ? (
                    <button className="button button-secondary" type="button" disabled={busy} onClick={() => void updateMember(member.id, { status: "removed" })}>Remove</button>
                  ) : null}
                </div>
              </article>
            ))}
            {members.length === 0 ? <p>No members are currently visible.</p> : null}
          </div>
          {activeRole && activeRole !== "captain" ? (
            <button className="button button-secondary" type="button" disabled={busy} onClick={() => void joinOrLeave("leave")}>Leave team</button>
          ) : team.visibility === "public" ? (
            <button className="button button-primary" type="button" disabled={busy} onClick={() => void joinOrLeave("join")}>Join team</button>
          ) : null}
        </section>

        {canManageTeam ? (
          <section className="account-panel">
            <div className="account-panel-heading"><div><h2>Team settings</h2><p>Team roles do not grant organization or platform permissions.</p></div></div>
            <form className="account-form" onSubmit={(event) => void updateTeam(event)}>
              <label className="auth-field">Team name<input required minLength={2} maxLength={120} value={editName} onChange={(event) => setEditName(event.target.value)} /></label>
              <label className="auth-field">Description<textarea maxLength={2000} value={editDescription} onChange={(event) => setEditDescription(event.target.value)} /></label>
              <label className="auth-field">Visibility<select value={editVisibility} onChange={(event) => setEditVisibility(event.target.value as "public" | "private")}><option value="private">Private</option><option value="public">Public</option></select></label>
              <label className="auth-field">Maximum members<input type="number" min={2} max={500} value={maxMembers} onChange={(event) => setMaxMembers(Number(event.target.value))} /></label>
              <button className="button button-primary" type="submit" disabled={busy}>Save settings</button>
            </form>
            <button className="button button-secondary" type="button" disabled={busy} onClick={() => void archiveTeam()}>Archive team</button>
          </section>
        ) : null}

        {canManageTeam ? <section className="account-panel">
          <div className="account-panel-heading"><div><h2>Invite members</h2><p>Only team captains and organization managers can invite members.</p></div></div>
          <form className="account-form" onSubmit={(event) => void inviteMember(event)}>
            <label className="auth-field">Email or username<input required minLength={3} maxLength={320} value={invitee} onChange={(event) => setInvitee(event.target.value)} /></label>
            <button className="button button-primary" type="submit" disabled={busy}>Send team invitation</button>
          </form>
          {developmentToken ? <p className="auth-alert auth-alert-success">Development invitation token: <code>{developmentToken}</code></p> : null}
          <div className="account-list">
            {invitations.filter((invitation) => invitation.status === "pending").map((invitation) => (
              <article className="dashboard-learning-row" key={invitation.id}>
                <div><strong>{invitation.email}</strong><p>Expires {new Date(invitation.expires_at).toLocaleDateString()}</p></div>
                <button className="button button-secondary" type="button" disabled={busy} onClick={() => void revokeInvitation(invitation.id)}>Revoke</button>
              </article>
            ))}
          </div>
        </section> : null}
      </div>
    </main>
  );
}
