"use client";

import { FormEvent, useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { ApiError, apiRequest } from "@/lib/api";

type Organization = {
  id: string;
  name: string;
  slug: string;
  role: string;
  description: string;
  visibility: "public" | "private";
};

type Member = {
  id: string;
  username: string;
  full_name: string;
  role: string;
  status: string;
};

type Team = {
  id: string;
  name: string;
  slug: string;
  description: string;
  visibility: "public" | "private";
  captain: { username: string; full_name: string | null } | null;
};

type Invitation = { id: string; email: string; status: string; expires_at: string };
type JoinRequest = { id: string; username: string; full_name: string; created_at: string };
type OrganizationDashboard = {
  active_members: number;
  teams: number;
  pending_invitations: number | null;
  pending_join_requests: number | null;
  recent_activity: { event_type: string; description: string; created_at: string }[];
};
type Alert = { kind: "error" | "success"; text: string };

export default function OrganizationWorkspace() {
  const params = useParams<{ organizationId: string }>();
  const router = useRouter();
  const organizationId = params.organizationId;
  const [organization, setOrganization] = useState<Organization | null>(null);
  const [members, setMembers] = useState<Member[]>([]);
  const [teams, setTeams] = useState<Team[]>([]);
  const [invitations, setInvitations] = useState<Invitation[]>([]);
  const [requests, setRequests] = useState<JoinRequest[]>([]);
  const [dashboard, setDashboard] = useState<OrganizationDashboard | null>(null);
  const [alert, setAlert] = useState<Alert | null>(null);
  const [busy, setBusy] = useState(false);
  const [teamName, setTeamName] = useState("");
  const [teamSlug, setTeamSlug] = useState("");
  const [teamVisibility, setTeamVisibility] = useState<"public" | "private">("private");
  const [invitee, setInvitee] = useState("");
  const [inviteRole, setInviteRole] = useState("member");
  const [developmentToken, setDevelopmentToken] = useState("");
  const [editName, setEditName] = useState("");
  const [editDescription, setEditDescription] = useState("");
  const [editVisibility, setEditVisibility] = useState<"public" | "private">("private");
  const [newOwnerMemberId, setNewOwnerMemberId] = useState("");

  const load = useCallback(async () => {
    try {
      const current = await apiRequest<Organization>(`/organizations/${organizationId}`);
      setOrganization(current);
      setEditName(current.name);
      setEditDescription(current.description);
      setEditVisibility(current.visibility);
      const teamResult = await apiRequest<{ items: Team[] }>(`/organizations/${organizationId}/teams`);
      setTeams(teamResult.items);
      if (current.role !== "public") {
        const [memberResult, dashboardResult] = await Promise.all([
          apiRequest<{ items: Member[] }>(`/organizations/${organizationId}/members`),
          apiRequest<OrganizationDashboard>(`/organizations/${organizationId}/dashboard`),
        ]);
        setMembers(memberResult.items);
        setDashboard(dashboardResult);
      }
      if (current.role === "owner" || current.role === "admin") {
        const [inviteResult, requestResult] = await Promise.all([
          apiRequest<{ items: Invitation[] }>(`/organizations/${organizationId}/invitations`),
          apiRequest<{ items: JoinRequest[] }>(`/organizations/${organizationId}/join-requests`),
        ]);
        setInvitations(inviteResult.items);
        setRequests(requestResult.items);
      }
    } catch (reason) {
      if (reason instanceof ApiError && reason.status === 401) {
        router.replace(`/login?next=/organizations/${organizationId}`);
      } else {
        setAlert({ kind: "error", text: reason instanceof Error ? reason.message : "Could not load this organization." });
      }
    }
  }, [organizationId, router]);

  useEffect(() => {
    void Promise.resolve().then(load);
  }, [load]);

  async function createTeam(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setAlert(null);
    try {
      await apiRequest(`/organizations/${organizationId}/teams`, {
        method: "POST",
        body: JSON.stringify({ name: teamName, slug: teamSlug, visibility: teamVisibility }),
      });
      setTeamName("");
      setTeamSlug("");
      setAlert({ kind: "success", text: "Team created." });
      await load();
    } catch (reason) {
      setAlert({ kind: "error", text: reason instanceof Error ? reason.message : "Could not create team." });
    } finally {
      setBusy(false);
    }
  }

  async function updateOrganization(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setAlert(null);
    try {
      await apiRequest(`/organizations/${organizationId}`, {
        method: "PATCH",
        body: JSON.stringify({
          name: editName,
          description: editDescription,
          visibility: editVisibility,
        }),
      });
      setAlert({ kind: "success", text: "Organization settings saved." });
      await load();
    } catch (reason) {
      setAlert({ kind: "error", text: reason instanceof Error ? reason.message : "Could not update organization." });
    } finally {
      setBusy(false);
    }
  }

  async function transferOwnership() {
    if (!newOwnerMemberId) return;
    setBusy(true);
    setAlert(null);
    try {
      await apiRequest(`/organizations/${organizationId}/transfer-ownership?new_owner_member_id=${encodeURIComponent(newOwnerMemberId)}`, { method: "POST" });
      setAlert({ kind: "success", text: "Organization ownership transferred." });
      setNewOwnerMemberId("");
      await load();
    } catch (reason) {
      setAlert({ kind: "error", text: reason instanceof Error ? reason.message : "Could not transfer ownership." });
    } finally {
      setBusy(false);
    }
  }

  async function leaveOrganization() {
    setBusy(true);
    setAlert(null);
    try {
      await apiRequest(`/organizations/${organizationId}/leave`, { method: "POST" });
      router.replace("/organizations");
    } catch (reason) {
      setAlert({ kind: "error", text: reason instanceof Error ? reason.message : "Could not leave organization." });
      setBusy(false);
    }
  }

  async function archiveOrganization() {
    if (!window.confirm("Archive this organization? Its members will lose access.")) return;
    setBusy(true);
    setAlert(null);
    try {
      await apiRequest(`/organizations/${organizationId}`, { method: "DELETE" });
      router.replace("/organizations");
    } catch (reason) {
      setAlert({ kind: "error", text: reason instanceof Error ? reason.message : "Could not archive organization." });
      setBusy(false);
    }
  }

  async function inviteMember(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setAlert(null);
    try {
      const result = await apiRequest<{ development_token?: string }>(`/organizations/${organizationId}/invitations`, {
        method: "POST",
        body: JSON.stringify({ email_or_username: invitee, role: inviteRole }),
      });
      setInvitee("");
      setDevelopmentToken(result.development_token || "");
      setAlert({ kind: "success", text: result.development_token ? "Invitation created. Share this development-only token with the invited user." : "Invitation created and sent through configured email." });
      await load();
    } catch (reason) {
      setAlert({ kind: "error", text: reason instanceof Error ? reason.message : "Could not send invitation." });
    } finally {
      setBusy(false);
    }
  }

  async function updateMember(memberId: string, changes: { role?: string; status?: string }) {
    setBusy(true);
    setAlert(null);
    try {
      await apiRequest(`/organizations/${organizationId}/members/${memberId}`, {
        method: "PATCH",
        body: JSON.stringify(changes),
      });
      setAlert({ kind: "success", text: "Membership updated." });
      await load();
    } catch (reason) {
      setAlert({ kind: "error", text: reason instanceof Error ? reason.message : "Could not update membership." });
    } finally {
      setBusy(false);
    }
  }

  async function reviewRequest(requestId: string, status: "approved" | "rejected") {
    setBusy(true);
    setAlert(null);
    try {
      await apiRequest(`/organizations/${organizationId}/join-requests/${requestId}`, {
        method: "PATCH",
        body: JSON.stringify({ status }),
      });
      setAlert({ kind: "success", text: `Membership request ${status}.` });
      await load();
    } catch (reason) {
      setAlert({ kind: "error", text: reason instanceof Error ? reason.message : "Could not review request." });
    } finally {
      setBusy(false);
    }
  }

  async function revokeInvitation(invitationId: string) {
    setBusy(true);
    setAlert(null);
    try {
      await apiRequest(`/organizations/${organizationId}/invitations/${invitationId}`, { method: "DELETE" });
      await load();
    } catch (reason) {
      setAlert({ kind: "error", text: reason instanceof Error ? reason.message : "Could not revoke invitation." });
    } finally {
      setBusy(false);
    }
  }

  if (!organization) {
    return <main className="account-page"><div className="account-container"><p className="auth-loading" role="status">Loading organization…</p>{alert ? <p className="auth-alert auth-alert-error" role="alert">{alert.text}</p> : null}</div></main>;
  }

  const canManageTeams = ["owner", "admin", "event_manager"].includes(organization.role);
  const canManageOrganization = organization.role === "owner" || organization.role === "admin";
  const canInviteAdmins = organization.role === "owner";

  return (
    <main className="account-page">
      <div className="account-container">
        <Link href="/organizations" className="account-back-link">← Organizations</Link>
        <header className="account-header">
          <div>
            <p className="eyebrow">{organization.visibility} organization · {organization.role}</p>
            <h1>{organization.name}</h1>
            <p className="account-muted">{organization.description || "Manage community membership and teams."}</p>
          </div>
          <Link className="button button-secondary" href="/dashboard">Dashboard</Link>
        </header>
        {alert ? <p className={`auth-alert ${alert.kind === "error" ? "auth-alert-error" : "auth-alert-success"}`} role={alert.kind === "error" ? "alert" : "status"}>{alert.text}</p> : null}

        {dashboard ? (
          <section className="account-stats" aria-label="Organization statistics">
            <article className="account-stat"><span>Active members</span><strong>{dashboard.active_members}</strong></article>
            <article className="account-stat"><span>Active teams</span><strong>{dashboard.teams}</strong></article>
            {dashboard.pending_invitations !== null ? <article className="account-stat"><span>Pending invitations</span><strong>{dashboard.pending_invitations}</strong></article> : null}
          </section>
        ) : null}
        {dashboard?.recent_activity.length ? (
          <section className="account-panel">
            <div className="account-panel-heading"><div><h2>Recent activity</h2><p>Management and membership events for this organization.</p></div></div>
            <div className="dashboard-timeline">
              {dashboard.recent_activity.map((activity, index) => (
                <article key={`${activity.event_type}-${activity.created_at}-${index}`}>
                  <strong>{activity.description}</strong>
                  <time dateTime={activity.created_at}>{new Date(activity.created_at).toLocaleString()}</time>
                </article>
              ))}
            </div>
          </section>
        ) : null}

        {canManageOrganization ? (
          <section className="account-panel">
            <div className="account-panel-heading"><div><h2>Organization settings</h2><p>Manage your organization profile and lifecycle.</p></div></div>
            <form className="account-form" onSubmit={(event) => void updateOrganization(event)}>
              <label className="auth-field">Name<input required minLength={2} maxLength={120} value={editName} onChange={(event) => setEditName(event.target.value)} /></label>
              <label className="auth-field">Description<textarea maxLength={2000} value={editDescription} onChange={(event) => setEditDescription(event.target.value)} /></label>
              <label className="auth-field">Visibility<select value={editVisibility} onChange={(event) => setEditVisibility(event.target.value as "public" | "private")}><option value="private">Private</option><option value="public">Public</option></select></label>
              <button className="button button-primary" type="submit" disabled={busy}>Save settings</button>
            </form>
            {organization.role === "owner" ? (
              <div className="account-form">
                <h3>Transfer ownership</h3>
                <label className="auth-field">New owner
                  <select value={newOwnerMemberId} onChange={(event) => setNewOwnerMemberId(event.target.value)}>
                    <option value="">Select an active member</option>
                    {members.filter((member) => member.status === "active" && member.role !== "owner").map((member) => <option value={member.id} key={member.id}>{member.full_name || member.username} (@{member.username})</option>)}
                  </select>
                </label>
                <button className="button button-secondary" type="button" disabled={busy || !newOwnerMemberId} onClick={() => void transferOwnership()}>Transfer ownership</button>
                <button className="button button-secondary" type="button" disabled={busy} onClick={() => void archiveOrganization()}>Archive organization</button>
              </div>
            ) : null}
          </section>
        ) : null}

        <section className="account-panel">
          <div className="account-panel-heading"><div><h2>Teams</h2><p>Team visibility and membership are enforced by the API.</p></div></div>
          <div className="dashboard-path-grid">
            {teams.map((team) => (
              <article className="dashboard-path-card" key={team.id}>
                <span className="eyebrow">{team.visibility} team</span>
                <h3>{team.name}</h3>
                <p>{team.description || "A team within this organization."}</p>
                <p className="account-muted">Captain: {team.captain?.full_name || team.captain?.username || "Not assigned"}</p>
                <Link className="button button-secondary" href={`/teams/${team.id}`}>Open team</Link>
              </article>
            ))}
            {teams.length === 0 ? <p>No visible teams yet.</p> : null}
          </div>
          {canManageTeams ? (
            <form className="account-form" onSubmit={(event) => void createTeam(event)}>
              <h3>Create a team</h3>
              <label className="auth-field">Team name<input required minLength={2} maxLength={120} value={teamName} onChange={(event) => setTeamName(event.target.value)} /></label>
              <label className="auth-field">URL slug<input required minLength={3} maxLength={80} pattern="[a-z0-9]+(?:-[a-z0-9]+)*" value={teamSlug} onChange={(event) => setTeamSlug(event.target.value)} /></label>
              <label className="auth-field">Visibility<select value={teamVisibility} onChange={(event) => setTeamVisibility(event.target.value as "public" | "private")}><option value="private">Private</option><option value="public">Public</option></select></label>
              <button className="button button-primary" type="submit" disabled={busy}>Create team</button>
            </form>
          ) : null}
        </section>

        {organization.role !== "public" ? (
          <section className="account-panel">
            <div className="account-panel-heading"><div><h2>Members</h2><p>Roles apply only within this organization.</p></div></div>
            <div className="account-list">
              {members.map((member) => (
                <article className="dashboard-learning-row" key={member.id}>
                  <div><strong>{member.full_name || member.username}</strong><p>@{member.username} · {member.status}</p></div>
                  <div className="account-row-actions">
                    <span>{member.role}</span>
                    {canManageOrganization && member.role !== "owner" ? (
                      <>
                        <select aria-label={`Role for ${member.username}`} value={member.role} disabled={busy} onChange={(event) => void updateMember(member.id, { role: event.target.value })}>
                          <option value="member">Member</option><option value="event_manager">Event manager</option><option value="challenge_author">Challenge author</option>
                          {canInviteAdmins ? <option value="admin">Admin</option> : null}
                        </select>
                        <button className="button button-secondary" type="button" disabled={busy} onClick={() => void updateMember(member.id, { status: "removed" })}>Remove</button>
                      </>
                    ) : null}
                  </div>
                </article>
              ))}
            </div>
          </section>
        ) : null}

        {canManageOrganization ? (
          <section className="account-panel">
            <div className="account-panel-heading"><div><h2>Invitations</h2><p>Invitations are email-bound and expire after seven days.</p></div></div>
            <form className="account-form" onSubmit={(event) => void inviteMember(event)}>
              <label className="auth-field">Email or username<input required minLength={3} maxLength={320} value={invitee} onChange={(event) => setInvitee(event.target.value)} /></label>
              <label className="auth-field">Organization role<select value={inviteRole} onChange={(event) => setInviteRole(event.target.value)}><option value="member">Member</option><option value="event_manager">Event manager</option><option value="challenge_author">Challenge author</option>{canInviteAdmins ? <option value="admin">Admin</option> : null}</select></label>
              <button className="button button-primary" type="submit" disabled={busy}>Send invitation</button>
            </form>
            {developmentToken ? <p className="auth-alert auth-alert-success">Development invitation token: <code>{developmentToken}</code></p> : null}
            <div className="account-list">
              {invitations.filter((item) => item.status === "pending").map((invitation) => (
                <article className="dashboard-learning-row" key={invitation.id}>
                  <div><strong>{invitation.email}</strong><p>Expires {new Date(invitation.expires_at).toLocaleDateString()}</p></div>
                  <button className="button button-secondary" type="button" disabled={busy} onClick={() => void revokeInvitation(invitation.id)}>Revoke</button>
                </article>
              ))}
            </div>
          </section>
        ) : null}

        {(organization.role === "owner" || organization.role === "admin") ? (
          <section className="account-panel">
            <div className="account-panel-heading"><div><h2>Join requests</h2><p>Review requests from prospective members.</p></div></div>
            <div className="account-list">
              {requests.map((request) => (
                <article className="dashboard-learning-row" key={request.id}>
                  <div><strong>{request.full_name || request.username}</strong><p>@{request.username}</p></div>
                  <div className="account-row-actions">
                    <button className="button button-primary" type="button" disabled={busy} onClick={() => void reviewRequest(request.id, "approved")}>Approve</button>
                    <button className="button button-secondary" type="button" disabled={busy} onClick={() => void reviewRequest(request.id, "rejected")}>Reject</button>
                  </div>
                </article>
              ))}
              {requests.length === 0 ? <p>No pending join requests.</p> : null}
            </div>
          </section>
        ) : null}
        {organization.role !== "owner" && organization.role !== "public" ? (
          <button className="button button-secondary" type="button" disabled={busy} onClick={() => void leaveOrganization()}>Leave organization</button>
        ) : null}
      </div>
    </main>
  );
}
