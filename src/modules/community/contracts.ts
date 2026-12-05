export type Organization = {
  id: string;
  name: string;
  slug: string;
  role: string;
  description: string;
  logo_url: string | null;
  website: string | null;
  organization_type: string;
  country: string | null;
  contact_email: string | null;
  visibility: "public" | "private";
  status: string;
};

export type Member = {
  id: string;
  username: string;
  full_name: string;
  role: string;
  status: string;
};

export type Invitation = {
  id: string;
  email: string;
  status: string;
  expires_at: string;
};

export type InvitationCreatedResponse = {
  development_token?: string;
};

export type JoinRequest = {
  id: string;
  username: string;
  full_name: string;
  created_at: string;
};

export type OrganizationDashboard = {
  active_members: number;
  teams: number;
  pending_invitations: number | null;
  pending_join_requests: number | null;
  recent_activity: { event_type: string; description: string; created_at: string }[];
};

export type Team = {
  id: string;
  organization_id: string;
  name: string;
  slug: string;
  description: string;
  logo_url: string | null;
  visibility: "public" | "private";
  max_members: number;
  status: string;
  captain: { username: string; full_name: string | null } | null;
  created_at: string;
  updated_at: string;
};

export type OrganizationTeam = Team;

export type TeamMember = {
  id: string;
  username: string;
  full_name: string;
  role: "captain" | "member";
  joined_at: string | null;
};

export type TeamDashboard = { active_members: number };

export type CommunitySummary = {
  organizations: {
    id: string;
    name: string;
    slug: string;
    role: string;
    visibility: "public" | "private";
    organization_type: string;
    description: string;
    status: string;
  }[];
  teams: {
    id: string;
    organization_id: string;
    organization_name: string;
    name: string;
    slug: string;
    role: string;
    visibility: "public" | "private";
    status: string;
  }[];
};