export type ChallengeSummary = {
  id: number;
  name: string;
  category: string;
  value: number;
  type: string;
  solves: number | null;
  solved_by_me: boolean;
  tags: string[];
  difficulty: string | null;
};

export type ChallengeHint = {
  id: number;
  title: string;
  cost: number;
  content: string | null;
};

export type ChallengeDetail = ChallengeSummary & {
  description: string;
  files: { index: number; name: string }[];
  hints: ChallengeHint[];
  attempts: number | null;
};

export type ChallengePage = {
  items: ChallengeSummary[];
  page: number;
  per_page: number;
  total: number;
  pages: number;
  categories: string[];
  difficulties: string[];
};

export type AttemptResult = {
  status:
    | "correct"
    | "incorrect"
    | "already_solved"
    | "ratelimited"
    | "paused"
    | "partial"
    | "unknown";
};

export type ChallengeWalkthrough = {
  challenge_id: number;
  markdown: string;
};

export type CtfdTeam = {
  id: string;
  label: string;
  role: string;
};

export type TeamOptions = {
  teams: CtfdTeam[];
  selected_team_id: string | null;
  personal_selected: boolean;
};

export type Handoff = {
  post_url: string;
  token: string;
  expires_at: string;
};

export type StatisticsStatus = "available" | "stale" | "unavailable";

export type StatisticsResponse<T> = {
  status: StatisticsStatus;
  fetched_at: string | null;
  message: string | null;
  statistics: T | null;
};

export type CategoryCount = { category: string; count: number };

export type PersonalStatistics = {
  score: number;
  rank: number | null;
  solved_challenges: number;
  submission_count: number;
  successful_submissions: number;
  available_challenges: number;
  category_progress: { category: string; solved: number; available: number }[];
  recent_solves: { challenge_name: string; category: string; solved_at: string }[];
};

export type AggregateStatistics = {
  published_challenges: number;
  total_submissions: number;
  total_solves: number;
  category_distribution: CategoryCount[];
  difficulty_distribution: CategoryCount[];
  difficulty_metadata_available: boolean;
  most_solved_challenges: { challenge_name: string; category: string; solves: number }[];
  recent_solve_activity_available: boolean;
};

export type Review = {
  id: string;
  reviewer_id: string;
  decision: "requested_changes" | "approved" | "rejected";
  comment: string;
  created_at: string;
};

export type Attachment = {
  id: string;
  original_filename: string;
  media_type: string;
  size_bytes: number;
  sha256: string;
  created_at: string;
};

export type ChallengeDraft = {
  id: string;
  title: string;
  short_description: string;
  category: string;
  difficulty: string;
  description_markdown: string;
  description_html: string;
  walkthrough_markdown: string;
  learning_objectives: string[];
  prerequisites: string[];
  challenge_type: string;
  point_value: number;
  author_id: string;
  reviewer_id: string | null;
  status:
    | "draft"
    | "in_review"
    | "changes_requested"
    | "approved"
    | "rejected"
    | "publishing"
    | "publishing_failed"
    | "reconciliation_required"
    | "published"
    | "archived";
  publish_status: "not_started" | "pending" | "failed" | "published";
  publish_error_code: string | null;
  has_flag: boolean;
  ctfd_challenge_id: number | null;
  created_at: string;
  updated_at: string;
  published_at: string | null;
  reviews: Review[];
  attachments: Attachment[];
  can_edit: boolean;
  can_review: boolean;
  can_publish: boolean;
  can_retry_publish: boolean;
  can_recover_publish: boolean;
  can_reconcile_publish: boolean;
  publish_attempts: PublishAttempt[];
  audit_events: ChallengeAuditEvent[];
};

export type PublishAttempt = {
  id: string;
  actor_user_id: string;
  attempt_number: number;
  outcome: "in_progress" | "published" | "failed" | "outcome_unknown";
  error_code: string | null;
  ctfd_challenge_id: number | null;
  created_at: string;
  completed_at: string | null;
};

export type ChallengeAuditEvent = {
  id: string;
  actor_user_id: string | null;
  event_type: string;
  created_at: string;
};

export type AdminSummary = {
  drafts: number;
  pending_reviews: number;
  approved: number;
  rejected: number;
  publishing: number;
  published: number;
  publishing_failures: number;
  reconciliation_required: number;
  archived: number;
};

export type AdminChallengePage = {
  items: ChallengeDraft[];
  total: number;
  page: number;
  page_size: number;
};

export type CtfdVerification = {
  ctfd_challenge_id: number;
  state: "visible" | "hidden" | "locked";
  verified_at: string;
  title: string;
  category: string;
  point_value: number;
};

export type Capabilities = { can_author: boolean; can_review: boolean; can_publish: boolean };