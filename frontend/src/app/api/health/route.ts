import { NextResponse } from "next/server";
export async function GET() {
  const apiUrl = process.env.API_INTERNAL_URL ?? "http://api:8000/api/v1";
  try {
    const response = await fetch(`${apiUrl}/health/ready`, {
      cache: "no-store",
      signal: AbortSignal.timeout(4000),
    });
    const body: unknown = await response.json();
    return NextResponse.json(body, { status: response.status });
  } catch {
    return NextResponse.json(
      {
        status: "degraded",
        service: "api",
        version: "unknown",
        dependencies: [],
      },
      { status: 503 },
    );
  }
}
