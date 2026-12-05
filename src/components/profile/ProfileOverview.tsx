"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { ApiError, apiRequest } from "@/shared/api/client";
import type { ItemsResponse, UserActivity } from "@/shared/api/contracts";
import type { LearningAchievement, LearningEnrollment } from "@/modules/academy/contracts";
import type { PersonalStatistics, StatisticsResponse } from "@/modules/ctf/contracts";

type OverviewErrors = {
  learning?: string;
  achievements?: string;
  ctf?: string;
  activity?: string;
};

function messageFor(reason: unknown): string {
  return reason instanceof Error ? reason.message : "This information could not be loaded.";
}

function learningHref(enrollment: LearningEnrollment): string {
  return enrollment.next_module_slug
    ? `/learn/${enrollment.path.id}/${enrollment.next_module_slug}`
    : `/learn/${enrollment.path.id}`;
}

export default function ProfileOverview() {
  const router = useRouter();
  const [enrollments, setEnrollments] = useState<LearningEnrollment[] | null>(null);
  const [achievements, setAchievements] = useState<LearningAchievement[] | null>(null);
  const [ctf, setCtf] = useState<StatisticsResponse<PersonalStatistics> | null>(null);
  const [activities, setActivities] = useState<UserActivity[] | null>(null);
  const [errors, setErrors] = useState<OverviewErrors>({});

  useEffect(() => {
    let active = true;
    Promise.allSettled([
      apiRequest<ItemsResponse<LearningEnrollment>>("/users/me/learning-enrollments"),
      apiRequest<ItemsResponse<LearningAchievement>>("/users/me/achievements"),
      apiRequest<StatisticsResponse<PersonalStatistics>>("/ctfd/statistics/me"),
      apiRequest<ItemsResponse<UserActivity>>("/users/me/activity?page=1&page_size=5"),
    ]).then(([learningResult, achievementsResult, ctfResult, activityResult]) => {
      if (!active) return;
      const results = [learningResult, achievementsResult, ctfResult, activityResult];
      if (results.some((result) =>
        result.status === "rejected"
        && result.reason instanceof ApiError
        && result.reason.status === 401
      )) {
        router.replace("/login?next=/profile");
        return;
      }

      const nextErrors: OverviewErrors = {};
      if (learningResult.status === "fulfilled") {
        setEnrollments(learningResult.value.items);
      } else {
        nextErrors.learning = messageFor(learningResult.reason);
      }
      if (achievementsResult.status === "fulfilled") {
        setAchievements(achievementsResult.value.items);
      } else {
        nextErrors.achievements = messageFor(achievementsResult.reason);
      }
      if (ctfResult.status === "fulfilled") {
        setCtf(ctfResult.value);
      } else {
        nextErrors.ctf = messageFor(ctfResult.reason);
      }
      if (activityResult.status === "fulfilled") {
        setActivities(activityResult.value.items);
      } else {
        nextErrors.activity = messageFor(activityResult.reason);
      }
      setErrors(nextErrors);
    });

    return () => {
      active = false;
    };
  }, [router]);

  return (
    <section className="profile-overview" aria-label="Your learning and CTF progress">
      <section className="account-panel">
        <div className="account-panel-heading">
          <div>
            <h2>Learning progress</h2>
            <p>Your enrolled paths and completed lessons.</p>
          </div>
          <Link className="path-link" href="/learn">Browse paths</Link>
        </div>
        {errors.learning ? <p className="auth-alert auth-alert-error" role="alert">{errors.learning}</p> : null}
        {enrollments === null && !errors.learning ? <p className="auth-loading" role="status">Loading learning progress…</p> : null}
        {enrollments?.length === 0 ? <p className="account-muted">You have not enrolled in a learning path yet.</p> : null}
        {enrollments?.slice(0, 3).map((enrollment) => (
          <article className="dashboard-learning-row" key={enrollment.id}>
            <div>
              <strong>{enrollment.path.title}</strong>
              <p>{enrollment.completed_modules} of {enrollment.total_modules} modules completed</p>
            </div>
            <span>{enrollment.progress_percent}%</span>
            <Link className="path-link" href={learningHref(enrollment)}>
              {enrollment.completed ? "Review" : "Continue"}
            </Link>
          </article>
        ))}
      </section>

      <section className="account-panel">
        <div className="account-panel-heading">
          <div>
            <h2>Learning achievements</h2>
            <p>Progress earned from completed lessons and paths.</p>
          </div>
        </div>
        {errors.achievements ? <p className="auth-alert auth-alert-error" role="alert">{errors.achievements}</p> : null}
        {achievements === null && !errors.achievements ? <p className="auth-loading" role="status">Loading achievements…</p> : null}
        {achievements?.length === 0 ? <p className="account-muted">No learning achievements are available yet.</p> : null}
        {achievements?.length ? (
          <div className="academy-achievement-grid">
            {achievements.filter((item) => item.earned).map((item) => (
              <article className="academy-achievement-earned" key={item.id}>
                <span aria-hidden="true">✦</span>
                <div><h3>{item.title}</h3><p>{item.description}</p><small>Earned</small></div>
              </article>
            ))}
            {!achievements.some((item) => item.earned) ? (
              <p className="account-muted">Complete lessons and learning paths to earn achievements.</p>
            ) : null}
          </div>
        ) : null}
      </section>

      <section className="account-panel">
        <div className="account-panel-heading">
          <div>
            <h2>CTF progress</h2>
            <p>Your verified CTFd score and recent solves.</p>
          </div>
          <Link className="path-link" href="/challenges">Open CTF Arena</Link>
        </div>
        {errors.ctf ? <p className="auth-alert auth-alert-error" role="alert">{errors.ctf}</p> : null}
        {!ctf && !errors.ctf ? <p className="auth-loading" role="status">Loading CTF progress…</p> : null}
        {ctf?.status === "unavailable" ? (
          <p className="account-muted">{ctf.message || "Link your CTFd account to see CTF progress."}</p>
        ) : null}
        {ctf?.statistics ? (
          <>
            {ctf.status === "stale" && ctf.message ? <p className="statistics-status statistics-status-stale" role="status">{ctf.message}</p> : null}
            <div className="account-stats">
              <article className="account-stat"><span>Points</span><strong>{ctf.statistics.score}</strong></article>
              <article className="account-stat"><span>Rank</span><strong>{ctf.statistics.rank === null ? "Unranked" : `#${ctf.statistics.rank}`}</strong></article>
              <article className="account-stat"><span>Challenges solved</span><strong>{ctf.statistics.solved_challenges}</strong></article>
            </div>
            {ctf.statistics.recent_solves.length ? (
              <ul className="profile-recent-solves">
                {ctf.statistics.recent_solves.slice(0, 3).map((solve) => (
                  <li key={`${solve.solved_at}:${solve.challenge_name}`}>
                    <span>{solve.challenge_name} · {solve.category}</span>
                    <time dateTime={solve.solved_at}>{new Date(solve.solved_at).toLocaleDateString()}</time>
                  </li>
                ))}
              </ul>
            ) : <p className="account-muted">No CTF solves recorded yet.</p>}
          </>
        ) : null}
      </section>

      <section className="account-panel">
        <div className="account-panel-heading">
          <div>
            <h2>Recent activity</h2>
            <p>Recent events associated with your account.</p>
          </div>
        </div>
        {errors.activity ? <p className="auth-alert auth-alert-error" role="alert">{errors.activity}</p> : null}
        {activities === null && !errors.activity ? <p className="auth-loading" role="status">Loading activity…</p> : null}
        {activities?.length === 0 ? <p className="account-muted">No recent activity.</p> : null}
        {activities?.length ? (
          <div className="dashboard-timeline">
            {activities.map((activity) => (
              <article key={activity.id}>
                <strong>{activity.description}</strong>
                <time dateTime={activity.created_at}>{new Date(activity.created_at).toLocaleString()}</time>
              </article>
            ))}
          </div>
        ) : null}
      </section>
    </section>
  );
}
