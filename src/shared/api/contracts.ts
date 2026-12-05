export type ApiUser = {
  id: string;
  username: string;
  email: string;
  full_name: string;
  profile_picture_url: string | null;
  biography: string | null;
  country: string | null;
  website: string | null;
  github_url: string | null;
  linkedin_url: string | null;
  email_verified: boolean;
  status: string;
  created_at: string;
  last_login_at: string | null;
};

export type ItemsResponse<T> = {
  items: T[];
};

export type DashboardResponse = {
  user: ApiUser;
  organization_count: number;
  organization_roles: string[];
  learning_paths_enrolled: number;
  completed_learning_modules: number;
  capabilities: {
    can_access_challenge_studio: boolean;
    can_access_academy_content: boolean;
  };
  challenge_status: "unavailable" | "available";
  notice: string;
};

export type UserActivity = {
  id: string;
  event_type: string;
  description: string;
  created_at: string;
};

export type UserNotification = {
  id: string;
  title: string;
  message: string;
  read_at: string | null;
  created_at: string;
};

export type NotificationListResponse = {
  items: UserNotification[];
  total: number;
  unread_count: number;
  page: number;
  page_size: number;
};