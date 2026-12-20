"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { ArrowRight, Eye, EyeOff, PackageCheck, Sparkles } from "lucide-react";
import { apiFetch } from "../../lib/api";
import GoogleSignInButton from "../components/GoogleSignInButton";
import { ZariaMark } from "../components/ZariaLogo";

export default function Login() {
  const router = useRouter();
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const [showPassword, setShowPassword] = useState(false);

  async function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    setLoading(true);
    const form = new FormData(event.currentTarget);
    try {
      const response = await apiFetch("/v1/auth/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          email: form.get("email"),
          password: form.get("password"),
        }),
      });
      const body = await response.json();
      if (!response.ok) {
        setError(body.error?.message ?? "Sign in failed.");
        return;
      }
      localStorage.setItem("blanket-run-token", body.data.access_token);
      router.replace("/dashboard");
    } catch {
      setError("Unable to reach authentication service.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <main className="auth-page grid min-h-screen items-center px-4 py-8 lg:grid-cols-2 lg:px-10">
      {/* Left Hero Panel */}
      <section className="order-2 mx-auto flex w-full max-w-xl flex-col justify-center py-6 lg:order-1 lg:min-h-[680px] lg:py-12 lg:pr-12">
        <Link href="/" className="mb-12 inline-flex w-fit items-center gap-3">
          <span className="grid h-11 w-11 place-items-center rounded-2xl bg-[var(--lime)] text-[var(--ink)]"><ZariaMark className="h-7 w-7" /></span>
          <span>
            <span className="block text-sm font-extrabold">Zaria</span>
            <span className="block text-xs text-[var(--muted)]">Neighbors helping neighbors</span>
          </span>
        </Link>
        <div>
          <span className="inline-flex items-center gap-1.5 rounded-full bg-[var(--surface-raised)] px-3 py-1.5 text-xs font-bold text-[var(--lime)]">
            <Sparkles className="h-3.5 w-3.5" />
            Winter relief, together
          </span>
          <h1 className="mt-5 text-4xl font-bold leading-tight text-[var(--cream)] sm:text-5xl">
            Good to see you <span className="text-[var(--lime)]">again.</span>
          </h1>
          <p className="mt-4 max-w-md text-base leading-7 text-[var(--muted)]">
            Pick up where you left off. Your next small act of kindness is waiting nearby.
          </p>
          <div className="mt-9 flex max-w-sm items-center gap-4 rounded-[20px] border border-[var(--line)] bg-[var(--surface)] p-4">
            <span className="grid h-12 w-12 shrink-0 place-items-center rounded-2xl bg-[var(--yellow)] text-[var(--ink)]"><PackageCheck className="h-6 w-6" /></span>
            <span>
              <span className="block text-sm font-bold text-[var(--cream)]">Every delivery matters.</span>
              <span className="mt-1 block text-xs leading-5 text-[var(--muted)]">Pick up, hand off, and help your neighborhood stay warm.</span>
            </span>
          </div>
        </div>
      </section>

      {/* Right Auth Card */}
      <section className="order-1 grid place-items-center py-2 lg:order-2 lg:py-12">
        <div className="w-full max-w-md">
          <form className="auth-card p-6 sm:p-8" onSubmit={submit}>
            <h2 className="text-2xl font-bold">Sign in</h2>
            <p className="mt-1 text-sm text-[var(--muted)]">
              Sign in to coordinate pickups, shelters, and active deliveries.
            </p>

            <div className="mt-6">
              <GoogleSignInButton label="Continue with Google" onError={setError} />
            </div>

            <div className="my-5 flex items-center gap-3 text-[11px] font-semibold uppercase tracking-wider text-[var(--muted)]">
              <span className="h-px flex-1 bg-[var(--line)]" />
              <span>or with email</span>
              <span className="h-px flex-1 bg-[var(--line)]" />
            </div>

            <label className="block text-xs font-bold text-[var(--muted)]">
              Email
              <input
                name="email"
                type="email"
                placeholder="you@example.com"
                autoComplete="email"
                className="auth-input mt-1.5 px-3.5 py-3 text-base font-normal"
                required
              />
            </label>

            <label className="mt-4 block text-xs font-bold text-[var(--muted)]">
              Password
              <div className="relative mt-1.5">
                <input
                  name="password"
                  type={showPassword ? "text" : "password"}
                  autoComplete="current-password"
                  className="auth-input pr-10 py-3 pl-3.5 text-base font-normal"
                  required
                />
                <button
                  type="button"
                  onClick={() => setShowPassword((v) => !v)}
                  className="absolute right-3 top-1/2 -translate-y-1/2 text-[var(--muted)]"
                  aria-label="Toggle password visibility"
                >
                  {showPassword ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                </button>
              </div>
            </label>

            {error && (
              <p className="auth-error mt-4 p-3 text-sm font-medium">
                {error}
              </p>
            )}

            <button className="auth-button-primary mt-6 w-full" type="submit" disabled={loading}>
              {loading ? "Signing in..." : "Sign in"}
              {!loading && <ArrowRight className="h-4 w-4" />}
            </button>

            <p className="mt-5 text-center text-sm text-[var(--muted)]">
              New to Zaria?{" "}
              <Link href="/register" className="auth-link font-bold">
                Create an account
              </Link>
            </p>
          </form>

          <p className="mt-4 text-center text-xs text-[var(--muted)]">Your next adventure starts with helping someone stay warm tonight.</p>
        </div>
      </section>
    </main>
  );
}
