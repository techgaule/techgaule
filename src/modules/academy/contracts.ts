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
  last_accessed_at: string | null;
  created_at: string;
};