import { describe, expect, test } from "vitest";
import { createPublicEnvironment } from "./environment";

describe("public environment policy", () => {
  test("development exposes only local development guidance", () => {
    const value = createPublicEnvironment({ appEnv: "development" });
    expect(value.environmentLabel).toBe("Local development");
    expect(value.showDemoNotice).toBe(false);
    expect(value.showDemoEmail).toBe(false);
  });

  test("demo defaults to the synthetic-data warning and hides the email", () => {
    const value = createPublicEnvironment({ appEnv: "demo" });
    expect(value.environmentLabel).toBe("Demo Workspace");
    expect(value.showDemoNotice).toBe(true);
    expect(value.showDemoEmail).toBe(false);
    expect(value.allowDemoAiGeneration).toBe(false);
  });

  test("production hides local and demo identity details", () => {
    const value = createPublicEnvironment({
      appEnv: "production",
      showDemoEmail: "true",
      showDemoNotice: "true",
    });
    expect(value.environmentLabel).toBeNull();
    expect(value.showDemoNotice).toBe(false);
    expect(value.showDemoEmail).toBe(false);
    expect(
      Object.keys(value).some((key) => /password|secret|token/i.test(key)),
    ).toBe(false);
  });
});
