"use client";

import { useCallback, useEffect, useState } from "react";
import type { FormEvent } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { ApiError, apiRequest } from "@/shared/api/client";
import type {
  ApiUser,
  DashboardResponse as DashboardPayload,
  ItemsResponse,
  NotificationListResponse,
  UserActivity as Activity,
} from "@/shared/api/contracts";
import type { LearningAchievement, LearningEnrollment, LearningPath } from "@/modules/academy/contracts";
import type { CommunitySummary } from "@/modules/community/contracts";
import type { LabProgress } from "@/modules/practice/contracts";
import type { ActiveSession } from "@/security/contracts";
import type {
  AggregateStatistics,
  PersonalStatistics,
  StatisticsResponse,
} from "@/modules/ctf/contracts";
import ProfileOverview from "@/components/profile/ProfileOverview";

type Alert = { kind: "error" | "success"; text: string };

function StatisticsStatusNote({
  result,
}: {
  result: StatisticsResponse<unknown>;
}) {
  if (result.status === "stale") {
    return <p className="statistics-status statistics-status-stale" role="status">{result.message || "Showing cached statistics."}</p>;
  }
  if (result.status === "unavailable") {
    return <p className="statistics-status" role="status">{result.message || "Statistics are unavailable."}</p>;
  }
  return result.fetched_at ? (
    <p className="statistics-updated">Updated {new Date(result.fetched_at).toLocaleString()}</p>
  ) : null;
}

function StatisticsDashboard({ personal }: { personal: StatisticsResponse<PersonalStatistics> | null }) {
  const [aggregate, setAggregate] = useState<StatisticsResponse<AggregateStatistics> | null>(null);
  const [aggregateDenied, setAggregateDenied] = useState(false);
  const [aggregateError, setAggregateError] = useState("");
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let active = true;
    apiRequest<StatisticsResponse<AggregateStatistics>>("/ctfd/statistics/admin")
      .then((result) => {
        if (active) setAggregate(result);
      })
      .catch((error: unknown) => {
        if (!active) return;
        if (error instanceof ApiError && error.status === 403) {
          setAggregateDenied(true);
        } else {
          setAggregateError("Platform statistics are temporarily unavailable.");
        }
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  const personalStats = personal?.statistics;
  const aggregateStats = aggregate?.statistics;

  return (
    <section className="ctf-statistics" aria-labelledby="ctf-statistics-title">
      <header className="account-panel">
        <div className="account-panel-heading">
          <div>
            <p className="eyebrow">CTFd practice</p>
            <h2 id="ctf-statistics-title">Statistics dashboard</h2>
            <p>Your progress and verified platform-wide challenge statistics.</p>
          </div>
        </div>
      </header>
      {loading ? <p className="auth-loading" role="status">Loading CTF statistics…</p> : null}
      {personal ? <StatisticsStatusNote result={personal} /> : null}

      <section className="account-stats" aria-label="Personal CTF statistics">
        {[
          ["Challenges solved", personalStats?.solved_challenges],
          ["Submissions", personalStats?.submission_count],
          ["Successful submissions", personalStats?.successful_submissions],
        ].map(([label, value]) => (
          <article className="account-stat" key={label as string}>
            <span>{label}</span>
            <strong>{typeof value === "number" ? value : personal ? "Unavailable" : "—"}</strong>
          </article>
        ))}
      </section>

      {personalStats ? (
        <>
          <section className="account-panel">
            <div className="account-panel-heading"><div><h2>Progress by category</h2><p>{personalStats.available_challenges} currently available challenges</p></div></div>
            {personalStats.category_progress.length ? (
              <div className="statistics-breakdown">
                {personalStats.category_progress.map((item) => (
                  <div className="statistics-breakdown-row" key={item.category}>
                    <span>{item.category}</span>
                    <div className="statistics-bar" role="img" aria-label={`${item.solved} of ${item.available} solved`}>
                      <span style={{ width: `${item.available ? Math.min(100, (item.solved / item.available) * 100) : 0}%` }} />
                    </div>
                    <strong>{item.solved}/{item.available}</strong>
                  </div>
                ))}
              </div>
            ) : <p className="account-muted">No categorized challenges are available yet.</p>}
          </section>
          <section className="account-panel">
            <div className="account-panel-heading"><div><h2>Recent solves</h2><p>Your latest successful submissions</p></div></div>
            {personalStats.recent_solves.length ? (
              <div className="dashboard-timeline">
                {personalStats.recent_solves.map((solve, index) => (
                  <article key={`${solve.solved_at}-${solve.challenge_name}-${index}`}>
                    <strong>{solve.challenge_name} <span className="account-muted">· {solve.category}</span></strong>
                    <time dateTime={solve.solved_at}>{new Date(solve.solved_at).toLocaleString()}</time>
                  </article>
                ))}
              </div>
            ) : <p className="account-muted">No solves recorded yet.</p>}
          </section>
        </>
      ) : !loading && personal?.status === "unavailable" ? (
        <section className="account-panel"><p className="account-muted">Link your CTF practice account to see category progress and solve activity.</p></section>
      ) : null}

      {aggregateDenied ? (
        <section className="account-panel"><h2>Platform statistics</h2><p className="account-muted">Platform-wide statistics are available to administrators only.</p></section>
      ) : null}
      {aggregateError ? <p className="auth-alert auth-alert-error" role="alert">{aggregateError}</p> : null}
      {aggregate ? <StatisticsStatusNote result={aggregate} /> : null}
      {aggregateStats ? (
        <>
          <section className="account-stats" aria-label="Platform CTF statistics">
            {[
              ["Published challenges", aggregateStats.published_challenges],
              ["Total submissions", aggregateStats.total_submissions],
              ["Total solves", aggregateStats.total_solves],
            ].map(([label, value]) => (
              <article className="account-stat" key={label as string}><span>{label}</span><strong>{value}</strong></article>
            ))}
          </section>
          <section className="account-panel">
            <div className="account-panel-heading"><div><h2>Challenge distribution</h2><p>Visible published challenges only</p></div></div>
            <div className="statistics-columns">
              <div><h3>Categories</h3>{aggregateStats.category_distribution.length ? aggregateStats.category_distribution.map((item) => <p key={item.category}>{item.category}<strong>{item.count}</strong></p>) : <p className="account-muted">No published challenges.</p>}</div>
              <div><h3>Difficulty</h3>{aggregateStats.difficulty_metadata_available ? aggregateStats.difficulty_distribution.map((item) => <p key={item.category}>{item.category}<strong>{item.count}</strong></p>) : <p className="account-muted">Difficulty metadata is unavailable.</p>}</div>
            </div>
          </section>
          <section className="account-panel">
            <div className="account-panel-heading"><div><h2>Most solved</h2><p>Top challenges among currently visible content</p></div></div>
            {aggregateStats.most_solved_challenges.length ? aggregateStats.most_solved_challenges.map((item) => (
              <article className="statistics-ranking-row" key={`${item.challenge_name}-${item.category}`}>
                <div><strong>{item.challenge_name}</strong><span>{item.category}</span></div><strong>{item.solves} solves</strong>
              </article>
            )) : <p className="account-muted">No published challenges have been solved yet.</p>}
          </section>
        </>
      ) : null}
    </section>
  );
}

function DashboardHeader({ user }: { user: ApiUser }) {
  return (
    <header className="account-header">
      <div>
        <h1>Welcome, {user.full_name}</h1>
        <p className="account-muted">
          Your learning journey, account details, and community spaces.
        </p>
      </div>
    </header>
  );
}

export default function Dashboard({
  initialSection = "overview",
}: {
  initialSection?: string;
}) {
  const router = useRouter();
  const [data, setData] = useState<DashboardPayload | null>(null);
  const [ctfScore, setCtfScore] = useState<{ score: number; rank: number | null } | null>(null);
  const [ctfScoreLoading, setCtfScoreLoading] = useState(true);
  const [ctfScoreUnavailable, setCtfScoreUnavailable] = useState(false);
  const [ctfPersonal, setCtfPersonal] = useState<StatisticsResponse<PersonalStatistics> | null>(null);
  const [enrollments, setEnrollments] = useState<LearningEnrollment[]>([]);
  const [availablePaths, setAvailablePaths] = useState<LearningPath[]>([]);
  const [achievements, setAchievements] = useState<LearningAchievement[]>([]);
  const [activities, setActivities] = useState<Activity[]>([]);
  const [notifications, setNotifications] = useState<NotificationListResponse["items"]>([]);
  const [notificationUnreadCount, setNotificationUnreadCount] = useState(0);
  const [labProgress, setLabProgress] = useState<LabProgress | null>(null);
  const [community, setCommunity] = useState<CommunitySummary>({ organizations: [], teams: [] });
  const [activeSection, setActiveSection] = useState(initialSection);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [dashboardLoading, setDashboardLoading] = useState(true);
  const [dashboardLoadAttempt, setDashboardLoadAttempt] = useState(0);

  useEffect(() => {
    let active = true;
    apiRequest<StatisticsResponse<PersonalStatistics>>("/ctfd/statistics/me")
      .then((result) => {
        if (!active) return;
        setCtfPersonal(result);
        if (result.statistics) {
          setCtfScore({
            score: result.statistics.score,
            rank: result.statistics.rank,
          });
        } else if (result.status === "unavailable") {
          setCtfScore({ score: 0, rank: null });
        } else {
          setCtfScoreUnavailable(true);
        }
      })
      .catch(() => {
        if (active) setCtfScoreUnavailable(true);
      })
      .finally(() => {
        if (active) setCtfScoreLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    let active = true;
    Promise.allSettled([
      apiRequest<DashboardPayload>("/users/me/dashboard"),
      apiRequest<ItemsResponse<LearningEnrollment>>("/users/me/learning-enrollments"),
      apiRequest<ItemsResponse<LearningPath>>("/users/me/learning-paths"),
      apiRequest<ItemsResponse<LearningAchievement>>("/users/me/achievements"),
      apiRequest<ItemsResponse<Activity>>("/users/me/dashboard/recent-activities"),
      apiRequest<NotificationListResponse>("/users/me/notifications?page_size=5"),
      apiRequest<LabProgress>("/labs/my-progress"),
      apiRequest<CommunitySummary>("/users/me/community-summary"),
    ])
      .then((results) => {
        if (!active) return;
        const [dashboard, learning, paths, badges, activity, notification, labs, organizationsResult] = results;
        if (dashboard.status === "fulfilled") {
          setData(dashboard.value);
        } else if (dashboard.reason instanceof ApiError && dashboard.reason.status === 401) {
          router.replace("/login?next=/dashboard");
          return;
        }
        if (learning.status === "fulfilled") setEnrollments(learning.value.items);
        if (paths.status === "fulfilled") setAvailablePaths(paths.value.items);
        if (badges.status === "fulfilled") setAchievements(badges.value.items);
        if (activity.status === "fulfilled") setActivities(activity.value.items);
        if (notification.status === "fulfilled") {
          setNotifications(notification.value.items);
          setNotificationUnreadCount(notification.value.unread_count);
        }
        if (labs.status === "fulfilled") setLabProgress(labs.value);
        if (organizationsResult.status === "fulfilled") setCommunity(organizationsResult.value);

        const rejected = results.find((result) => result.status === "rejected") as PromiseRejectedResult | undefined;
        if (dashboard.status !== "fulfilled" || (rejected && rejected.reason instanceof ApiError && rejected.reason.status === 0)) {
          setError(rejected?.reason instanceof Error ? rejected.reason.message : "Some dashboard information could not be loaded.");
        }
      })
      .finally(() => {
        if (active) setDashboardLoading(false);
      });
    return () => {
      active = false;
    };
  }, [dashboardLoadAttempt, router]);

  async function enroll(pathId: string) {
    setBusy(true);
    setError("");
    try {
      await apiRequest(`/users/me/learning-paths/${pathId}/enroll`, { method: "POST" });
      const [dashboard, learning, badges, activity] = await Promise.all([
        apiRequest<DashboardPayload>("/users/me/dashboard"),
        apiRequest<ItemsResponse<LearningEnrollment>>("/users/me/learning-enrollments"),
        apiRequest<ItemsResponse<LearningAchievement>>("/users/me/achievements"),
        apiRequest<ItemsResponse<Activity>>("/users/me/dashboard/recent-activities"),
      ]);
      setData(dashboard);
      setEnrollments(learning.items);
      setAchievements(badges.items);
      setActivities(activity.items);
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
      setNotificationUnreadCount((count) => Math.max(0, count - 1));
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not update notification.");
    }
  }

  if (!data) {
    return (
      <main className="account-page">
        <div className="account-container">
          {error ? <p className="auth-alert auth-alert-error" role="alert">{error}</p> : null}
          {dashboardLoading ? <p className="auth-loading" role="status">Loading your account…</p> : null}
          {!dashboardLoading && error ? (
            <button
              className="button button-secondary"
              type="button"
              onClick={() => {
                setError("");
                setDashboardLoading(true);
                setDashboardLoadAttempt((attempt) => attempt + 1);
              }}
            >
              Retry loading dashboard
            </button>
          ) : null}
        </div>
      </main>
    );
  }

  return (
    <main className="account-page dashboard-page">
      <div className="dashboard-main">
        <nav className="dashboard-section-nav" aria-label="Dashboard sections">
          {[
            ["overview", "Overview"],
            ["learning", "Learning paths"],
            ["achievements", "Achievements"],
            ["ctf-statistics", "CTF statistics"],
            ["activity", "Activity history"],
            ["notifications", "Notifications"],
            ["practice-labs", "Practice Labs"],
            ["organizations", "Organizations"],
          ].map(([id, label]) => (
            <button
              type="button"
              key={id}
              className={activeSection === id ? "dashboard-nav-active" : ""}
              aria-pressed={activeSection === id}
              onClick={() => setActiveSection(id)}
            >
              {label}
            </button>
          ))}
        </nav>
        {data.capabilities.can_access_challenge_studio || data.capabilities.can_access_academy_content ? (
          <nav className="dashboard-admin-nav" aria-label="Creator and administrator tools">
            {data.capabilities.can_access_challenge_studio ? <Link href="/challenge-management">Challenge Studio</Link> : null}
            {data.capabilities.can_access_academy_content ? <Link href="/academy/admin">Academy Content</Link> : null}
          </nav>
        ) : null}
        <DashboardHeader user={data.user} />
        {busy ? <p className="auth-loading" role="status">Working…</p> : null}
        {error ? <p className="auth-alert auth-alert-error" role="alert">{error}</p> : null}
          {activeSection === "overview" ? (
            <>
              <section className="account-stats" aria-label="Learning statistics">
                <article className="account-stat"><span>Learning paths enrolled</span><strong>{data.learning_paths_enrolled}</strong></article>
                <article className="account-stat"><span>Completed modules</span><strong>{data.completed_learning_modules}</strong></article>
                <article className="account-stat">
                  <span>Challenge points</span>
                  <div className="dashboard-points">
                    <strong>
                      {ctfScore
                        ? `${ctfScore.score} pts`
                        : ctfScoreLoading ? "Loading…" : ctfScoreUnavailable ? "Unavailable" : "—"}
                    </strong>
                    <span className="dashboard-rank-badge">
                      {ctfScore
                        ? ctfScore.rank === null ? "Unranked" : `Rank #${ctfScore.rank}`
                        : ctfScoreUnavailable ? "Unavailable" : " "}
                    </span>
                  </div>
                </article>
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
                  <article className="dashboard-learning-row" key={item.id}><div><strong>{item.path.title}</strong><p>{item.completed_modules} of {item.total_modules} modules completed</p></div><span>{item.progress_percent}%</span><Link className="path-link" href={item.next_module_slug ? `/learn/${item.path.id}/${item.next_module_slug}` : `/learn/${item.path.id}`}>{item.completed ? "Review" : "Resume"}</Link></article>
                )) : (
                  <><p>No learning paths enrolled yet.</p><button className="button button-primary" type="button" onClick={() => setActiveSection("learning")}>Browse paths</button></>
                )}
              </section>
            </>
          ) : null}
          {activeSection === "learning" ? (
            <section className="account-panel">
              <div className="account-panel-heading"><div><h2>Learning paths</h2><p>Browse database-backed learning paths.</p></div><Link className="path-link" href="/learn">Open academy</Link></div>
              <div className="dashboard-path-grid">
                {availablePaths.map((path) => {
                  const enrollment = enrollments.find((item) => item.path.id === path.id);
                  return (
                    <article className="dashboard-path-card" key={path.id}>
                      <span className="eyebrow">{path.category}</span><h3>{path.title}</h3><p>{path.description}</p><span className="dashboard-difficulty">{path.difficulty}</span>
                      {enrollment ? (
                        <Link
                          className="button button-secondary"
                          href={enrollment.next_module_slug
                            ? `/learn/${path.id}/${enrollment.next_module_slug}`
                            : `/learn/${path.id}`}
                        >
                          {enrollment.completed ? "Review path" : "Resume learning"}
                        </Link>
                      ) : (
                        <button className="button button-secondary" type="button" disabled={busy} onClick={() => void enroll(path.id)}>Enroll</button>
                      )}
                    </article>
                  );
                })}
              </div>
            </section>
          ) : null}
          {activeSection === "achievements" ? (
            <section className="account-panel" aria-labelledby="achievements-title">
              <div className="account-panel-heading"><div><h2 id="achievements-title">Learning achievements</h2><p>Badges are awarded automatically from completed lesson and path progress.</p></div></div>
              <div className="academy-achievement-grid">{achievements.map((achievement) => (
                <article className={achievement.earned ? "academy-achievement-earned" : ""} key={achievement.id}>
                  <span aria-hidden="true">{achievement.earned ? "✦" : "◇"}</span>
                  <div><h3>{achievement.title}</h3><p>{achievement.description}</p>{!achievement.earned ? <small>{achievement.progress} / {achievement.target}</small> : <small>Earned</small>}</div>
                </article>
              ))}</div>
            </section>
          ) : null}
          {activeSection === "ctf-statistics" ? <StatisticsDashboard personal={ctfPersonal} /> : null}
          {activeSection === "activity" ? (
            <section className="account-panel"><div className="account-panel-heading"><div><h2>Activity history</h2><p>Recent account and learning events.</p></div></div>
              {activities.length ? <div className="dashboard-timeline">{activities.map((item) => <article key={item.id}><strong>{item.description}</strong><time dateTime={item.created_at}>{new Date(item.created_at).toLocaleString()}</time></article>)}</div> : <p className="account-muted">No activity yet.</p>}
            </section>
          ) : null}
          {activeSection === "notifications" ? (
            <section className="account-panel"><div className="account-panel-heading"><div><h2>Notifications</h2><p>Account and learning updates.</p></div></div>
              {notificationUnreadCount ? <p className="account-muted">{notificationUnreadCount} unread</p> : <p className="account-muted">No unread notifications.</p>}
              {notifications.length ? notifications.map((item) => (
                <article className="dashboard-notification" key={item.id}><div><strong>{item.title}</strong><p>{item.message}</p></div>{item.read_at ? <span>Read</span> : <button type="button" onClick={() => void markNotificationRead(item.id)}>Mark read</button>}</article>
              )) : <p className="account-muted">No notifications.</p>}
            </section>
          ) : null}
          {activeSection === "practice-labs" ? (
            <section className="account-panel">
              <div className="account-panel-heading"><div><h2>Practice Labs</h2><p>Your version-pinned lab attempts and completions.</p></div><Link className="path-link" href="/practice">Open Practice Labs</Link></div>
              {labProgress === null ? <p className="auth-loading" role="status">Loading Practice Lab progress…</p> : labProgress.summary.started === 0 ? <p className="account-muted">No Practice Lab attempts yet.</p> : (
                <>
                  <div className="account-stats">
                    <article className="account-stat"><span>Started</span><strong>{labProgress.summary.started}</strong></article>
                    <article className="account-stat"><span>In progress</span><strong>{labProgress.summary.in_progress}</strong></article>
                    <article className="account-stat"><span>Completed</span><strong>{labProgress.summary.completed}</strong></article>
                  </div>
                  {labProgress.in_progress.map((item) => {
                    const percent = item.total_checkpoints ? Math.round((item.completed_checkpoints / item.total_checkpoints) * 100) : 0;
                    return <article className="dashboard-learning-row" key={item.attempt_id}><div><strong>{item.title}</strong><p>Version {item.version_number}</p></div><span>{percent}%</span><Link className="path-link" href={`/practice/${item.slug}/work?attempt_id=${item.attempt_id}`}>Resume</Link></article>;
                  })}
                  {labProgress.completed.slice(0, 5).map((item) => (
                    <article className="dashboard-learning-row" key={`${item.slug}-${item.version_number}-${item.completed_at}`}><div><strong>{item.title}</strong><p>Version {item.version_number}</p></div><Link className="path-link" href={`/practice/${item.slug}`}>Review</Link></article>
                  ))}
                </>
              )}
            </section>
          ) : null}
          {activeSection === "organizations" ? (
            <section className="account-panel">
              <div className="account-panel-heading"><div><h2>Organizations</h2><p>Your memberships and accessible communities.</p></div><Link className="path-link" href="/organizations">Manage organizations</Link></div>
              {community.organizations.length ? <div className="dashboard-path-grid">{community.organizations.map((organization) => (
                <article className="dashboard-path-card" key={organization.id}><span className="eyebrow">{organization.role}</span><h3>{organization.name}</h3><p>{organization.description || "Community organization"}</p><Link className="button button-secondary" href={`/organizations/${organization.id}`}>Open organization</Link></article>
              ))}</div> : <p className="account-muted">No organization memberships found.</p>}
              {community.teams.length ? <div className="dashboard-timeline" aria-label="Team memberships"><h3>Teams</h3>{community.teams.map((team) => (
                <article key={team.id}><strong>{team.name}</strong><p>{team.organization_name} · {team.role}</p><Link className="path-link" href={`/teams/${team.id}`}>Open team</Link></article>
              ))}</div> : <p className="account-muted">No team memberships found.</p>}
            </section>
          ) : null}
      </div>
    </main>
  );
}

export function ProfileSettings() {
  const router = useRouter();
  const [user, setUser] = useState<ApiUser | null>(null);
  const [alert, setAlert] = useState<Alert | null>(null);
  const [sessions, setSessions] = useState<ActiveSession[]>([]);
  const [sessionsLoading, setSessionsLoading] = useState(true);
  const [sessionsError, setSessionsError] = useState("");
  const [sessionBusy, setSessionBusy] = useState(false);
  const [profile, setProfile] = useState({ username: "", full_name: "", country: "", biography: "", website: "", github_url: "", linkedin_url: "", profile_picture_url: "" });
  const [password, setPassword] = useState({ current_password: "", new_password: "", confirm_password: "" });
  const [busy, setBusy] = useState(false);

  const loadSessions = useCallback(async () => {
    const response = await apiRequest<ItemsResponse<ActiveSession>>("/users/me/settings/sessions");
    setSessions(response.items);
    setSessionsError("");
  }, []);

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
      .catch((reason: unknown) => {
        if (reason instanceof ApiError && reason.status === 401) {
          router.replace("/login?next=/profile");
        }
      });
    void apiRequest<ItemsResponse<ActiveSession>>("/users/me/settings/sessions")
      .then((response) => {
        setSessions(response.items);
        setSessionsError("");
      })
      .catch(() => setSessionsError("Active sessions could not be loaded. Please try again."))
      .finally(() => setSessionsLoading(false));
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
      try {
        await loadSessions();
      } catch {
        setSessionsError("Active sessions could not be refreshed.");
      }
    } catch (reason) {
      setAlert({ kind: "error", text: reason instanceof Error ? reason.message : "Password update failed." });
    } finally {
      setBusy(false);
    }
  }

  async function revokeSession(sessionId: string) {
    setSessionBusy(true);
    setSessionsError("");
    try {
      const current = sessions.find((session) => session.id === sessionId)?.current ?? false;
      await apiRequest<void>(`/users/me/settings/sessions/${sessionId}`, { method: "DELETE" });
      setSessions((active) => active.filter((session) => session.id !== sessionId));
      if (current) {
        router.replace("/login");
        router.refresh();
        return;
      }
      setAlert({ kind: "success", text: "The selected session has been revoked." });
    } catch (reason) {
      setSessionsError(reason instanceof Error ? reason.message : "The session could not be revoked.");
    } finally {
      setSessionBusy(false);
    }
  }

  async function revokeOtherSessions() {
    setSessionBusy(true);
    setSessionsError("");
    try {
      const result = await apiRequest<{ revoked_count: number }>(
        "/users/me/settings/sessions/revoke-others",
        { method: "POST" },
      );
      setSessions((active) => active.filter((session) => session.current));
      setAlert({
        kind: "success",
        text: `${result.revoked_count} other session${result.revoked_count === 1 ? "" : "s"} revoked.`,
      });
    } catch (reason) {
      setSessionsError(reason instanceof Error ? reason.message : "Other sessions could not be revoked.");
    } finally {
      setSessionBusy(false);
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
        <ProfileOverview />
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
        <section className="account-panel" id="account-security">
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
        <section className="account-panel" aria-labelledby="active-sessions-title">
          <div className="account-panel-heading">
            <div>
              <h2 id="active-sessions-title">Active sessions</h2>
              <p>Review and sign out sessions connected to your account.</p>
            </div>
            <button
              className="button button-secondary"
              type="button"
              onClick={() => void revokeOtherSessions()}
              disabled={sessionBusy || sessionsLoading || !sessions.some((session) => !session.current)}
            >
              Sign out other sessions
            </button>
          </div>
          <p className="account-muted">
            This list shows when each session started and expires; it does not identify a device or location.
          </p>
          {sessionsLoading ? <p className="auth-loading" role="status">Loading active sessions…</p> : null}
          {sessionsError ? <p className="auth-alert auth-alert-error" role="alert">{sessionsError}</p> : null}
          {!sessionsLoading && !sessionsError && sessions.length === 0 ? (
            <p className="account-muted">No active sessions were found.</p>
          ) : null}
          {sessions.length ? (
            <ul className="active-session-list">
              {sessions.map((session) => (
                <li className="active-session-row" key={session.id}>
                  <div>
                    <strong>{session.current ? "This session" : "Other session"}</strong>
                    <p>
                      Started{" "}
                      <time dateTime={session.created_at}>
                        {new Date(session.created_at).toLocaleString()}
                      </time>
                    </p>
                    <p>
                      Expires{" "}
                      <time dateTime={session.expires_at}>
                        {new Date(session.expires_at).toLocaleString()}
                      </time>
                    </p>
                  </div>
                  <button
                    className="button button-secondary"
                    type="button"
                    onClick={() => void revokeSession(session.id)}
                    disabled={sessionBusy || sessionsLoading}
                  >
                    {session.current ? "Sign out this session" : "Revoke"}
                  </button>
                </li>
              ))}
            </ul>
          ) : null}
        </section>
      </div>
    </main>
  );
}
