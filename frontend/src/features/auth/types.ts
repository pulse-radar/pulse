export interface AuthUser {
  id: string;
  email: string;
  full_name: string;
  is_active: boolean;
  is_verified: boolean;
  avatar_url: string | null;
  created_at: string;
}

export interface AuthOrganization {
  id: string;
  name: string;
  slug: string;
  is_personal: boolean;
  role: "OWNER" | "ADMIN" | "MEMBER" | "VIEWER" | string;
}

export interface AuthMeResponse {
  user: AuthUser;
  organization: AuthOrganization;
}

export interface AuthTokenResponse {
  access_token: string;
  refresh_token: string;
  token_type: string;
  expires_in: number;
  user: AuthUser;
  organization: AuthOrganization;
}

