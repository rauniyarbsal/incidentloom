import type { NextConfig } from "next";

const appEnvironment = process.env.NEXT_PUBLIC_APP_ENV ?? "development";
const apiUrl =
  process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000/api/v1";
if (["demo", "production"].includes(appEnvironment)) {
  if (!apiUrl.startsWith("https://"))
    throw new Error("Deployed frontend builds require an HTTPS API URL");
  if (/localhost|127\.0\.0\.1/.test(apiUrl))
    throw new Error("Deployed frontend builds cannot target a local API URL");
}

const nextConfig: NextConfig = {
  output: "standalone",
  poweredByHeader: false,
  reactStrictMode: true,
};

export default nextConfig;
