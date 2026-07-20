"use client";

import { Activity, ArrowRight, LockKeyhole } from "lucide-react";
import { useRouter } from "next/navigation";
import { FormEvent, useEffect, useState } from "react";
import { useAuth } from "@/components/auth-provider";
import { product } from "@/config/product";
import {
  PUBLIC_DEMO_WARNING,
  type PublicEnvironment,
  publicEnvironment,
} from "@/config/environment";

export default function LoginPage() {
  const router = useRouter();
  const { accessToken, initializing, login } = useAuth();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    if (!initializing && accessToken) router.replace("/");
  }, [accessToken, initializing, router]);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      await login(email, password);
      router.replace("/");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Login failed");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <main className="grid min-h-screen bg-background lg:grid-cols-[1.1fr_0.9fr]">
      <section className="login-visual relative hidden overflow-hidden border-r border-subtle p-12 lg:flex lg:flex-col lg:justify-between">
        <div className="relative flex items-center gap-3">
          <span className="grid h-9 w-9 place-items-center rounded-md bg-primary text-primary-foreground shadow-sm">
            <Activity size={19} />
          </span>
          <span className="font-semibold">{product.name}</span>
        </div>
        <div className="relative max-w-xl">
          <p className="text-sm font-medium text-information">
            {product.tagline}
          </p>
          <h1 className="mt-4 text-4xl font-semibold leading-tight tracking-tight">
            Reconstruct incidents with evidence and operational memory.
          </h1>
          <p className="mt-5 max-w-lg leading-7 text-brand-panel-muted">
            {product.description}
          </p>
        </div>
        {publicEnvironment.environmentLabel && (
          <p className="relative text-xs text-brand-panel-muted">
            Identity foundation · {publicEnvironment.environmentLabel}
          </p>
        )}
      </section>
      <section className="flex items-center justify-center bg-surface-inset/35 p-6 sm:p-12">
        <div className="w-full max-w-md">
          <div className="mb-8 lg:hidden">
            <span className="inline-flex items-center gap-2 font-semibold">
              <Activity size={20} className="text-primary" />
              {product.name}
            </span>
          </div>
          <div className="mb-8">
            <div className="mb-5 grid h-11 w-11 place-items-center rounded-xl bg-primary/10 text-primary">
              <LockKeyhole size={20} />
            </div>
            <h2 className="text-2xl font-semibold tracking-tight">
              Sign in to your workspace
            </h2>
            <p className="mt-2 text-sm text-muted-foreground">
              Use your organization credentials to continue.
            </p>
          </div>
          <form onSubmit={submit} className="space-y-5">
            <label className="block text-sm font-medium">
              Email address
              <input
                autoComplete="email"
                type="email"
                required
                value={email}
                onChange={(event) => setEmail(event.target.value)}
                className="mt-2 h-11 w-full rounded-lg border bg-card px-3 outline-none transition focus:border-primary focus:ring-2 focus:ring-primary/20"
                placeholder="you@company.com"
              />
            </label>
            <label className="block text-sm font-medium">
              Password
              <input
                autoComplete="current-password"
                type="password"
                required
                minLength={8}
                value={password}
                onChange={(event) => setPassword(event.target.value)}
                className="mt-2 h-11 w-full rounded-lg border bg-card px-3 outline-none transition focus:border-primary focus:ring-2 focus:ring-primary/20"
              />
            </label>
            {error && (
              <div role="alert" className="alert-danger p-3">
                {error}
              </div>
            )}
            <button
              disabled={submitting || initializing}
              className="btn-primary h-11 w-full"
            >
              {submitting ? "Signing in…" : "Sign in"}
              <ArrowRight size={16} />
            </button>
          </form>
          <LoginEnvironmentNotices environment={publicEnvironment} />
        </div>
      </section>
    </main>
  );
}

export function LoginEnvironmentNotices({
  environment,
}: {
  environment: PublicEnvironment;
}) {
  return (
    <>
      {environment.showDemoNotice && (
        <div role="note" className="alert-warning mt-7 p-3 text-xs leading-5">
          {PUBLIC_DEMO_WARNING}
        </div>
      )}
      {environment.isDevelopment && (
        <div className="mt-7 rounded-lg border bg-muted/40 p-3 text-xs leading-5 text-muted-foreground">
          <span className="font-medium text-foreground">Local account:</span>{" "}
          admin@incidentloom.local
        </div>
      )}
      {environment.showDemoEmail && (
        <div className="mt-4 rounded-lg border bg-muted/40 p-3 text-xs leading-5 text-muted-foreground">
          <span className="font-medium text-foreground">Demo account:</span>{" "}
          demo@incidentloom.app
        </div>
      )}
    </>
  );
}
