export type LearningPath = {
  id: string;
  slug: string;
  title: string;
  description: string;
  category: string;
  difficulty: string;
  thumbnail: string | null;
};

export type LearningEnrollment = {
  id: string;
  path: LearningPath;
  progress_percent: number;
  completed_modules: number;
  total_modules: number;
  completed: boolean;
  next_module_slug: string | null;
  last_accessed_at: string | null;
  created_at: string;
};

export type LearningModule = {
  id: string;
  slug: string;
  title: string;
  position: number;
  content_markdown: string;
  progress_id: string;
  completed: boolean;
};

export type LearningPathDetail = {
  path: LearningPath;
  modules: LearningModule[];
};

export type AuthoringModule = {
  id: string;
  slug: string;
  title: string;
  position: number;
  published: boolean;
  path_id: string;
  path_title: string;
  content_markdown: string;
};

export type LearningAchievement = {
  id: string;
  title: string;
  description: string;
  earned: boolean;
  progress: number;
  target: number;
};
