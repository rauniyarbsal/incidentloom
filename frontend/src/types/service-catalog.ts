export type ServiceTier = "tier_1" | "tier_2" | "tier_3" | "internal";
export type LifecycleStatus =
  | "production"
  | "staging"
  | "deprecated"
  | "retired";

export interface Team {
  id: string;
  name: string;
  slug: string;
  description: string | null;
  createdAt: string;
  updatedAt: string;
}

export interface Service {
  id: string;
  name: string;
  slug: string;
  description: string | null;
  tier: ServiceTier;
  lifecycleStatus: LifecycleStatus;
  repositoryUrl: string | null;
  runbookUrl: string | null;
  owningTeam: Team;
  createdAt: string;
  updatedAt: string;
  version: number;
}

export interface ServiceList {
  items: Service[];
  total: number;
  offset: number;
  limit: number;
}

export interface CreateServiceInput {
  owningTeamId: string;
  name: string;
  slug: string;
  description?: string;
  tier: ServiceTier;
  lifecycleStatus: LifecycleStatus;
  repositoryUrl?: string;
  runbookUrl?: string;
}
