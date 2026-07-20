export type Role = "viewer" | "responder" | "admin";

export interface Organization {
  id: string;
  name: string;
  slug: string;
}

export interface CurrentUser {
  id: string;
  email: string;
  displayName: string;
  role: Role;
  capabilities: string[];
  organization: Organization;
}

export interface TokenResponse {
  accessToken: string;
  tokenType: "Bearer";
  expiresIn: number;
  csrfToken: string;
  user: CurrentUser;
}
