export type LabCategory = {
  id: string;
  slug: string;
  name: string;
  description: string;
  is_active: boolean;
};

export type LabCheckpoint = {
  id: string;
  position: number;
  title: string;
  prompt: string;
  is_required: boolean;
  solved: boolean;
  has_answer?: boolean;
};

export type LabSummary = {
  id: string;
  slug: string;
  version_number: number;
  title: string;
  summary: string;
  description_markdown: string;
  learning_objectives: string[];
  required_knowledge: string[];
  instructions_markdown: string;
  difficulty: "beginner" | "easy" | "medium" | "hard";
  estimated_minutes: number;
  status: "draft" | "published" | "retired";
  published_at: string | null;
  category: LabCategory;
  is_completed?: boolean;
  has_in_progress_attempt?: boolean;
  checkpoints: LabCheckpoint[];
};

export type LabDetails = LabSummary & {
  can_start: boolean;
  prerequisites: { slug: string; title: string; is_completed: boolean }[];
};

export type LabAttempt = {
  attempt_id: string;
  status: "in_progress" | "completed" | "abandoned";
  started_at: string;
  completed_at: string | null;
  lab: LabSummary;
  progress: {
    completed_checkpoints: number;
    total_checkpoints: number;
    completed_required_checkpoints: number;
    required_checkpoints: number;
  };
};

export type LabSubmissionResult = {
  correct: boolean;
  message: string;
  checkpoint_id: string;
  completed_checkpoints: number;
  total_checkpoints: number;
  completed_required_checkpoints: number;
  required_checkpoints: number;
  completed: boolean;
};

export type LabProgress = {
  summary: { started: number; completed: number; in_progress: number };
  in_progress: {
    attempt_id: string;
    slug: string;
    title: string;
    version_number: number;
    started_at: string;
    completed_checkpoints: number;
    total_checkpoints: number;
  }[];
  completed: {
    slug: string;
    title: string;
    version_number: number;
    completed_at: string;
  }[];
};

export type LabAuthorCapabilities = {
  can_author: boolean;
  can_publish: boolean;
  can_manage_categories: boolean;
};

export type LabAuthorCheckpoint = Omit<LabCheckpoint, "solved">;
export type LabAuthorVersion = Omit<LabSummary, "category" | "checkpoints"> & {
  category_slug: string;
  prerequisites: string[];
  checkpoints: LabAuthorCheckpoint[];
};

export type LabAuthorRecord = {
  id: string;
  slug: string;
  author_id: string;
  versions: LabAuthorVersion[];
};

export type LabAuthor = { id: string; username: string; status: string };
export type Items<T> = { items: T[] };
