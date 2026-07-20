"use client";

import { useQuery } from "@tanstack/react-query";
import { useAuth } from "@/components/auth-provider";
import { getCurrentUser } from "@/lib/auth-api";

export function useCurrentUser() {
  const { accessToken } = useAuth();
  return useQuery({
    queryKey: ["current-user", accessToken],
    queryFn: () => getCurrentUser(accessToken as string),
    enabled: Boolean(accessToken),
    staleTime: 60_000,
    retry: false,
  });
}
