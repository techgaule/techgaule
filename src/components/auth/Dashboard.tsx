"use client";

import { FormEvent, useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { ApiUser, apiRequest } from "@/lib/api";

type DashboardPayload = {
  user: ApiUser;
  organization_count: number;
  organization_roles: string[];
  learning_paths_enrolled: number;
  completed_learning_modules: number;
  challenge_status: "unavailable" | "available";
  notice: string;
};

type LearningPath = {
  id: string;
  slug: string;
  title: string;
  description: string;
  category: string;
  difficulty: string;
  thumbnail: string | null;
};

type LearningEnrollment = {
  id: string;
  path: LearningPath;
  progress_percent: number;
  completed_modules: number;
  total_modules: number;
  completed: boolean;
  last_accessed_at: string | null;
  created_at: string;
};

type Activity = {
  id: string;
  event_type: string;
  description: string;
  created_at: string;
};

type Notification = {
  id: string;
  title: string;
  message: string;
  read_at: string | null;
  created_at: string;
};

type Alert = { kind: "error" | "success"; text: string };

function DashboardHeader({ user, onLogout }: { user: ApiUser; onLogout: () => void }) {
  return (
    <header className="account-header">
      <div>
        <Link href="/" className="account-back-link">← TechGaule home</Link>
        <p className="eyebrow">Learner dashboard</p>
        <h1>Welcome, {user.full_name}</h1>
        <p className="account-muted">
          Your learning journey, account details, and community spaces.
        </p>
      </div>
      <div className="account-header-actions">
        <Link className="button button-secondary" href="/profile">Profile settings</Link>
        <button className="button button-secondary" type="button" onClick={onLogout}>
          Sign out
        </button>
      </div>
    </header>
  );
}

export default function Dashboard() {
  const router = useRouter();
  const [data, setData] = useState<DashboardPayload | null>(null);
  const [enrollments, setEnrollments] = useState<LearningEnrollment[]>([]);
  const [availablePaths, setAvailablePaths] = useState<LearningPath[]>([]);
  const [activities, setActivities] = useState<Activity[]>([]);
  const [notifications, setNotifications] = useState<Notification[]>([]);
  const [activeSection, setActiveSection] = useState("overview");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    Promise.all([
      apiRequest<DashboardPayload>("/users/me/dashboard"),
      apiRequest<{ items: LearningEnrollment[] }>("/users/me/learning-enrollments"),
      apiRequest<{ items: LearningPath[] }>("/users/me/learning-paths"),
      apiRequest<{ items: Activity[] }>("/users/me/dashboard/recent-activities"),
      apiRequest<{ items: Notification[] }>("/users/me/notifications?page_size=5"),
    ])
      .then(([dashboard, learning, paths, activity, notification]) => {
        setData(dashboard);
        setEnrollments(learning.items);
        setAvailablePaths(paths.items);
        setActivities(activity.items);
        setNotifications(notification.items);
      })
      .catch(() => router.replace("/login?next=/dashboard"));
  }, [router]);

  async function logout() {
    setBusy(true);
    setError("");
    try {
      await apiRequest<void>("/auth/logout", { method: "POST" });
      router.replace("/login");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Sign out failed.");
    } finally {
      setBusy(false);
    }
  }

  async function enroll(pathId: string) {
    setBusy(true);
    setError("");
    try {
      await apiRequest(`/users/me/learning-paths/${pathId}/enroll`, { method: "POST" });
      const learning = await apiRequest<{ items: LearningEnrollment[] }>("/users/me/learning-enrollments");
      setEnrollments(learning.items);
      setActiveSection("learning");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Enrollment failed.");
    } finally {
      setBusy(false);
    }
  }

  async function markNotificationRead(notificationId: string) {
    try {
      await apiRequest(`/users/me/notifications/${notificationId}/read`, { method: "PATCH" });
      setNotifications((current) =>
        current.map((item) =>
          item.id === notificationId ? { ...item, read_at: new Date().toISOString() } : item,
        ),
      );
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not update notification.");
    }
  }

  if (!data) {
    return (
      <main className="account-page">
        <div className="account-container">
          {error ? <p className="auth-alert auth-alert-error" role="alert">{error}</p> : null}
          <p className="auth-loading" role="status">Loading your account…</p>
        </div>
      </main>
    );
  }

  return (
    <main className="account-page">
      <div className="dashboard-shell">
        <aside className="dashboard-sidebar" aria-label="Dashboard navigation">
          <Link href="/" className="dashboard-brand"><span className="dashboard-brand-mark">TG</span><span>TechGaule</span></Link>
          <nav>
            {[
              ["overview", "Overview"],
              ["learning", "Learning Paths"],
              ["activity", "Activity History"],
              ["notifications", "Notifications"],
            ].map(([id, label]) => (
              <button type="button" key={id} className={activeSection === id ? "dashboard-nav-active" : ""} onClick={() => setActiveSection(id)}>
                {label}
              </button>
            ))}
            <Link href="/profile">My Profile</Link>
            <Link href="/profile">Account &amp; Security</Link>
            <Link href="/organizations">Organizations &amp; Teams</Link>
          </nav>
          <button className="dashboard-sidebar-logout" type="button" onClick={() => void logout()} disabled={busy}>Logout</button>
        </aside>
        <div className="dashboard-main">
          <DashboardHeader user={data.user} onLogout={() => void logout()} />
          {busy ? <p className="auth-loading" role="status">Working…</p> : null}
          {error ? <p className="auth-alert auth-alert-error" role="alert">{error}</p> : null}
          {activeSection === "overview" ? (
            <>
              <section className="account-stats" aria-label="Learning statistics">
                <article className="account-stat"><span>Learning paths enrolled</span><strong>{data.learning_paths_enrolled}</strong></article>
                <article className="account-stat"><span>Completed modules</span><strong>{data.completed_learning_modules}</strong></article>
                <article className="account-stat"><span>Challenge points</span><strong>Unavailable</strong></article>
              </section>
              <section className="account-panel">
                <div className="account-panel-heading"><div><h2>Account overview</h2><p>Manage your profile and account security.</p></div><Link className="path-link" href="/profile">Edit profile →</Link></div>
                <dl className="account-details">
                  <div><dt>Username</dt><dd>{data.user.username}</dd></div>
                  <div><dt>Email</dt><dd>{data.user.email}</dd></div>
                  <div><dt>Email verification</dt><dd>{data.user.email_verified ? "Verified" : "Not verified"}</dd></div>
                  <div><dt>Member since</dt><dd>{new Date(data.user.created_at).toLocaleDateString()}</dd></div>
                </dl>
              </section>
              <section className="account-panel account-notice">
                <span className="eyebrow">Continue learning</span>
                {enrollments.length ? enrollments.slice(0, 3).map((item) => (
                  <article className="dashboard-learning-row" key={item.id}><div><strong>{item.path.title}</strong><p>{item.completed_modules} of {item.total_modules} modules completed</p></div><span>{item.progress_percent}%</span></article>
                )) : (
                  <><p>No learning paths enrolled yet.</p><button className="button button-primary" type="button" onClick={() => setActiveSection("learning")}>Browse paths</button></>
                )}
              </section>
            </>
          ) : null}
          {activeSection === "learning" ? (
            <section className="account-panel">
              <div className="account-panel-heading"><div><h2>Learning paths</h2><p>Browse database-backed learning paths.</p></div></div>
              <div className="dashboard-path-grid">
                {availablePaths.map((path) => {
                  const enrolled = enrollments.some((item) => item.path.id === path.id);
                  return (
                    <article className="dashboard-path-card" key={path.id}>
                      <span className="eyebrow">{path.category}</span><h3>{path.title}</h3><p>{path.description}</p><span className="dashboard-difficulty">{path.difficulty}</span>
                      <button className="button button-secondary" type="button" disabled={busy || enrolled} onClick={() => void enroll(path.id)}>{enrolled ? "Enrolled" : "Enroll"}</button>
                    </article>
                  );
                })}
              </div>
            </section>
          ) : null}
          {activeSection === "activity" ? (
            <section className="account-panel"><div className="account-panel-heading"><div><h2>Activity history</h2><p>Recent account and learning events.</p></div></div>
              {activities.length ? <div className="dashboard-timeline">{activities.map((item) => <article key={item.id}><strong>{item.description}</strong><time dateTime={item.created_at}>{new Date(item.created_at).toLocaleString()}</time></article>)}</div> : <p className="account-muted">No activity yet.</p>}
            </section>
          ) : null}
          {activeSection === "notifications" ? (
            <section className="account-panel"><div className="account-panel-heading"><div><h2>Notifications</h2><p>Account and learning updates.</p></div></div>
              {notifications.length ? notifications.map((item) => (
                <article className="dashboard-notification" key={item.id}><div><strong>{item.title}</strong><p>{item.message}</p></div>{item.read_at ? <span>Read</span> : <button type="button" onClick={() => void markNotificationRead(item.id)}>Mark read</button>}</article>
              )) : <p className="account-muted">No notifications.</p>}
            </section>
          ) : null}
        </div>
      </div>
    </main>
  );
}

export function ProfileSettings() {
  const router = useRouter();
  const [user, setUser] = useState<ApiUser | null>(null);
  const [alert, setAlert] = useState<Alert | null>(null);
  const [profile, setProfile] = useState({ username: "", full_name: "", country: "", biography: "", website: "", github_url: "", linkedin_url: "", profile_picture_url: "" });
  const [password, setPassword] = useState({ current_password: "", new_password: "", confirm_password: "" });
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    apiRequest<ApiUser>("/auth/me")
      .then((current) => {
        setUser(current);
        setProfile({
          username: current.username,
          full_name: current.full_name,
          country: current.country || "",
          biography: current.biography || "",
          profile_picture_url: current.profile_picture_url || "",
          website: current.website || "",
          github_url: current.github_url || "",
          linkedin_url: current.linkedin_url || "",
        });
      })
      .catch(() => router.replace("/login?next=/profile"));
  }, [router]);

  async function saveProfile(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setAlert(null);
    setBusy(true);
    try {
      const updated = await apiRequest<ApiUser>("/auth/me", {
        method: "PATCH",
        body: JSON.stringify({
          username: profile.username,
          full_name: profile.full_name,
          country: profile.country || null,
          biography: profile.biography || null,
          profile_picture_url: profile.profile_picture_url || null,
          website: profile.website || null,
          github_url: profile.github_url || null,
          linkedin_url: profile.linkedin_url || null,
        }),
      });
      setUser(updated);
      setAlert({ kind: "success", text: "Profile updated." });
    } catch (reason) {
      setAlert({ kind: "error", text: reason instanceof Error ? reason.message : "Profile update failed." });
    } finally {
      setBusy(false);
    }
  }

  async function uploadAvatar(event: FormEvent<HTMLInputElement>) {
    const file = event.currentTarget.files?.[0];
    if (!file) return;
    setAlert(null);
    setBusy(true);
    try {
      const form = new FormData();
      form.append("file", file);
      const updated = await apiRequest<{ profile_picture_url: string }>("/users/me/avatar", {
        method: "POST",
        body: form,
        headers: {},
      });
      setProfile((current) => ({ ...current, profile_picture_url: updated.profile_picture_url }));
      setAlert({ kind: "success", text: "Avatar updated." });
    } catch (reason) {
      setAlert({ kind: "error", text: reason instanceof Error ? reason.message : "Avatar upload failed." });
    } finally {
      setBusy(false);
      event.currentTarget.value = "";
    }
  }

  async function changePassword(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setAlert(null);
    if (password.new_password !== password.confirm_password) {
      setAlert({ kind: "error", text: "The new passwords do not match." });
      return;
    }
    setBusy(true);
    try {
      await apiRequest<void>("/auth/change-password", {
        method: "POST",
        body: JSON.stringify({
          current_password: password.current_password,
          new_password: password.new_password,
        }),
      });
      setPassword({ current_password: "", new_password: "", confirm_password: "" });
      setAlert({ kind: "success", text: "Password changed. Your other sessions have been signed out." });
    } catch (reason) {
      setAlert({ kind: "error", text: reason instanceof Error ? reason.message : "Password update failed." });
    } finally {
      setBusy(false);
    }
  }

  if (!user) {
    return <main className="account-page"><div className="account-container"><p className="auth-loading" role="status">Loading your profile…</p></div></main>;
  }

  return (
    <main className="account-page">
      <div className="account-container">
        <header className="account-header">
          <div>
            <Link href="/dashboard" className="account-back-link">← Dashboard</Link>
            <p className="eyebrow">Account settings</p>
            <h1>Your profile</h1>
            <p className="account-muted">Edit the profile information visible to you on TechGaule.</p>
          </div>
        </header>
        {alert ? <p className={`auth-alert auth-alert-${alert.kind}`} role={alert.kind === "error" ? "alert" : "status"}>{alert.text}</p> : null}
        <section className="account-panel">
          <div className="account-panel-heading">
            <div><h2>Profile information</h2><p>Username and email are read-only for now.</p></div>
          </div>
          <form className="account-form" onSubmit={saveProfile}>
            <label className="auth-field" htmlFor="profile-full-name"><span>Full name</span><input id="profile-full-name" value={profile.full_name} onChange={(event) => setProfile({ ...profile, full_name: event.target.value })} minLength={2} maxLength={120} required /></label>
            <label className="auth-field" htmlFor="profile-username"><span>Username</span><input id="profile-username" value={profile.username} onChange={(event) => setProfile({ ...profile, username: event.target.value })} minLength={3} maxLength={32} required /></label>
            <label className="auth-field" htmlFor="profile-email"><span>Email</span><input id="profile-email" value={user.email} disabled /></label>
            <label className="auth-field" htmlFor="profile-country"><span>Country</span><input id="profile-country" value={profile.country} onChange={(event) => setProfile({ ...profile, country: event.target.value })} maxLength={80} /></label>
            <label className="auth-field" htmlFor="profile-picture"><span>Profile picture URL</span><input id="profile-picture" type="url" inputMode="url" placeholder="https://…" value={profile.profile_picture_url} onChange={(event) => setProfile({ ...profile, profile_picture_url: event.target.value })} /></label>
            <label className="auth-field" htmlFor="profile-avatar"><span>Upload avatar</span><input id="profile-avatar" type="file" accept="image/png,image/jpeg" disabled={busy} onChange={(event) => void uploadAvatar(event)} /></label>
            <label className="auth-field" htmlFor="profile-biography"><span>Biography</span><textarea id="profile-biography" value={profile.biography} onChange={(event) => setProfile({ ...profile, biography: event.target.value })} maxLength={500} rows={4} /></label>
            <label className="auth-field" htmlFor="profile-website"><span>Website</span><input id="profile-website" type="url" value={profile.website} onChange={(event) => setProfile({ ...profile, website: event.target.value })} placeholder="https://…" /></label>
            <label className="auth-field" htmlFor="profile-github"><span>GitHub profile</span><input id="profile-github" type="url" value={profile.github_url} onChange={(event) => setProfile({ ...profile, github_url: event.target.value })} placeholder="https://github.com/…" /></label>
            <label className="auth-field" htmlFor="profile-linkedin"><span>LinkedIn profile</span><input id="profile-linkedin" type="url" value={profile.linkedin_url} onChange={(event) => setProfile({ ...profile, linkedin_url: event.target.value })} placeholder="https://linkedin.com/in/…" /></label>
            <button className="button button-primary" type="submit" disabled={busy}>Save profile</button>
          </form>
        </section>
        <section className="account-panel">
          <div className="account-panel-heading">
            <div><h2>Change password</h2><p>Changing your password signs out your other active sessions.</p></div>
          </div>
          <form className="account-form" onSubmit={changePassword}>
            <label className="auth-field" htmlFor="current-password"><span>Current password</span><input id="current-password" type="password" autoComplete="current-password" value={password.current_password} onChange={(event) => setPassword({ ...password, current_password: event.target.value })} required /></label>
            <label className="auth-field" htmlFor="new-password"><span>New password</span><input id="new-password" type="password" autoComplete="new-password" value={password.new_password} onChange={(event) => setPassword({ ...password, new_password: event.target.value })} minLength={12} maxLength={128} required /><small>12–128 characters with upper/lowercase, a number, and a symbol.</small></label>
            <label className="auth-field" htmlFor="confirm-new-password"><span>Confirm new password</span><input id="confirm-new-password" type="password" autoComplete="new-password" value={password.confirm_password} onChange={(event) => setPassword({ ...password, confirm_password: event.target.value })} minLength={12} maxLength={128} required /></label>
            <button className="button button-secondary" type="submit" disabled={busy}>Change password</button>
          </form>
        </section>
      </div>
    </main>
  );
}
