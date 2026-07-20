export type AppEnvironment = "development" | "demo" | "production";

type PublicEnvironmentInput = {
  appEnv?: string;
  showDemoEmail?: string;
  showDemoNotice?: string;
  allowDemoAiGeneration?: string;
};

export function createPublicEnvironment(input: PublicEnvironmentInput) {
  const appEnv: AppEnvironment = ["demo", "production"].includes(
    input.appEnv ?? "",
  )
    ? (input.appEnv as AppEnvironment)
    : "development";
  return {
    appEnv,
    isDevelopment: appEnv === "development",
    isDemo: appEnv === "demo",
    environmentLabel:
      appEnv === "development"
        ? "Local development"
        : appEnv === "demo"
          ? "Portfolio Demo"
          : null,
    showDemoEmail:
      appEnv === "demo" && input.showDemoEmail?.toLowerCase() === "true",
    showDemoNotice:
      appEnv === "demo" && input.showDemoNotice?.toLowerCase() !== "false",
    allowDemoAiGeneration:
      appEnv === "demo" &&
      input.allowDemoAiGeneration?.toLowerCase() === "true",
  } as const;
}

export type PublicEnvironment = ReturnType<typeof createPublicEnvironment>;

export const publicEnvironment = createPublicEnvironment({
  appEnv: process.env.NEXT_PUBLIC_APP_ENV,
  showDemoEmail: process.env.NEXT_PUBLIC_SHOW_DEMO_EMAIL,
  showDemoNotice: process.env.NEXT_PUBLIC_SHOW_DEMO_NOTICE,
  allowDemoAiGeneration: process.env.NEXT_PUBLIC_DEMO_ALLOW_AI_GENERATION,
});

export const PUBLIC_DEMO_WARNING =
  "IncidentLoom is a portfolio reference implementation using synthetic data. Do not enter confidential, proprietary, credential, or production incident information.";
