"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useRef, useState } from "react";
import { ArrowRight, Check, Compass, Loader2, PackagePlus, Truck } from "lucide-react";
import { apiFetch } from "../../../lib/api";
import { ZariaMark } from "../../components/ZariaLogo";
import {
  ContributionIntent,
  decodeDisplayClaims,
  exchangeCodeForTokens,
  intentToPath,
} from "../../../lib/oauth";

const INTENTS: {
  id: ContributionIntent;
  title: string;
  desc: string;
  icon: typeof Truck;
}[] = [
  {
    id: "VOLUNTEER_RUNNER",
    title: "Deliver blankets",
    desc: "Open Dispatch Board",
    icon: Truck,
  },
  {
    id: "DONATION_SORTER",
    title: "Donate or run a hub",
    desc: "Open New Donation",
    icon: PackagePlus,
  },
  {
    id: "SHELTER_SUPPORT",
    title: "Coordinate a shelter",
    desc: "Open Shelters & Triage",
    icon: Compass,
  },
];

function makeUsername(fullName: string, email: string) {
  const seed = (fullName || email.split("@")[0] || "helper")
    .toLowerCase()
    .replace(/[^a-z0-9._-]+/g, ".")
    .replace(/^[^a-z0-9]+/, "")
    .slice(0, 20);
  return `${seed || "helper"}-${crypto.randomUUID().slice(0, 6)}`;
}

function CallbackInner() {
  const router = useRouter();
  const params = useSearchParams();
  const startedRef = useRef(false);

  const [status, setStatus] = useState<"loading" | "setup" | "error">("loading");
  const [error, setError] = useState("");
  const [accessToken, setAccessToken] = useState("");
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [city, setCity] = useState("");
  const [intent, setIntent] = useState<ContributionIntent>("VOLUNTEER_RUNNER");
  const [hasExistingProfile, setHasExistingProfile] = useState(false);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    if (startedRef.current) return;
    startedRef.current = true;

    const oauthError = params.get("error");
    const oauthErrorDesc = params.get("error_description");
    const code = params.get("code");
    const state = params.get("state") ?? "";

    void (async () => {
      try {
        if (oauthError) {
          throw new Error(
            oauthErrorDesc ||
              (oauthError === "invalid_request"
                ? "Google sign-in is not enabled on the Cognito user pool yet."
                : `Google sign-in returned: ${oauthError}`)
          );
        }
        if (!code) {
          throw new Error("Missing authorization code from Google sign-in.");
        }

        const tokens = await exchangeCodeForTokens(code, state);
        localStorage.setItem("blanket-run-token", tokens.accessToken);
        setAccessToken(tokens.accessToken);
        if (tokens.intent) setIntent(tokens.intent);

        const displayClaims = decodeDisplayClaims(tokens.idToken);
        if (displayClaims.name) setFullName(displayClaims.name);
        if (displayClaims.email) setEmail(displayClaims.email);

        const meRes = await apiFetch("/v1/users/me", {
          headers: { Authorization: `Bearer ${tokens.accessToken}` },
        });
        if (meRes.ok) {
          setHasExistingProfile(true);
          const meBody = (await meRes.json().catch(() => null)) as {
            data?: {
              full_name?: string | null;
              city?: string | null;
              contribution_role?: string | null;
            };
          } | null;
          const profile = meBody?.data;
          if (profile?.full_name && profile?.city) {
            router.replace(intentToPath(tokens.intent ?? profile.contribution_role));
            return;
          }
          if (
            profile?.full_name &&
            profile.full_name !== "User" &&
            !displayClaims.name
          ) {
            setFullName(profile.full_name);
          }
          if (profile?.city) setCity(profile.city);
        }

        setStatus("setup");
      } catch (err) {
        setError(err instanceof Error ? err.message : "Could not complete Google sign-in.");
        setStatus("error");
      }
    })();
  }, [params, router]);

  async function saveProfile(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    if (fullName.trim().length < 2) {
      setError("Enter your name to continue.");
      return;
    }
    if (!city.trim()) {
      setError("Enter your city so we can show relevant nearby needs.");
      return;
    }

    setSaving(true);
    try {
      const authHeaders = { Authorization: `Bearer ${accessToken}` };
      let response = hasExistingProfile
        ? await apiFetch("/v1/users/me", {
            method: "PATCH",
            headers: authHeaders,
            body: JSON.stringify({
              full_name: fullName.trim(),
              city: city.trim(),
              contribution_role: intent,
            }),
          })
        : await apiFetch("/v1/users/profile", {
            method: "POST",
            headers: authHeaders,
            body: JSON.stringify({
              full_name: fullName.trim(),
              username: makeUsername(fullName, email),
              city: city.trim(),
              interests: [],
              contribution_role: intent,
            }),
          });
      if (response.status === 409) {
        response = await apiFetch("/v1/users/me", {
          method: "PATCH",
          headers: authHeaders,
          body: JSON.stringify({
            full_name: fullName.trim(),
            city: city.trim(),
            contribution_role: intent,
          }),
        });
      }
      if (!response.ok) {
        const body = await response.json().catch(() => null);
        throw new Error(
          body?.error?.message ?? `Could not save your profile (HTTP ${response.status}).`
        );
      }
      router.replace(intentToPath(intent));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save your profile.");
      setSaving(false);
    }
  }

  return (
    <main className="auth-page grid min-h-screen place-items-center px-4 py-8">
      <section className="auth-card w-full max-w-lg p-6 sm:p-8">
        <div className="mb-6 flex items-center gap-2.5">
          <span className="grid h-10 w-10 place-items-center rounded-2xl bg-[var(--lime)] text-[var(--ink)]">
            <ZariaMark className="h-7 w-7" />
          </span>
          <span className="text-sm font-extrabold">Zaria</span>
        </div>

        {status === "loading" && (
          <div className="py-8 text-center">
            <Loader2 className="mx-auto h-8 w-8 animate-spin text-[var(--lime)]" />
            <h1 className="mt-4 text-xl font-bold">Signing you in with Google...</h1>
            <p className="mt-1.5 text-sm text-[var(--muted)]">
              Completing secure OAuth verification.
            </p>
          </div>
        )}

        {status === "error" && (
          <div>
            <h1 className="text-2xl font-bold">Google sign-in could not finish</h1>
            <p className="auth-error mt-4 p-3 text-sm font-medium" role="alert">
              {error}
            </p>
            <div className="mt-6 flex flex-wrap gap-3">
              <Link href="/login" className="auth-button-primary text-sm">
                Back to sign in
              </Link>
              <Link href="/explore" className="auth-button-secondary text-sm">
                Explore live map
              </Link>
            </div>
          </div>
        )}

        {status === "setup" && (
          <form onSubmit={(e) => void saveProfile(e)} noValidate>
            <h1 className="text-2xl font-bold">One quick step</h1>
            <p className="mt-1.5 text-sm text-[var(--muted)]">
              Signed in{email ? ` as ${email}` : " with Google"}. Pick where to start and your city.
            </p>

            <div className="mt-5 grid gap-2.5 sm:grid-cols-3">
              {INTENTS.map((item) => {
                const Icon = item.icon;
                const active = intent === item.id;
                return (
                  <button
                    key={item.id}
                    type="button"
                    onClick={() => setIntent(item.id)}
                    aria-pressed={active}
                    className={`rounded-2xl border p-3 text-left transition ${
                      active
                        ? "border-[var(--lime)] bg-[#1c2615]"
                        : "border-[var(--line)] bg-[#0f0f0f] hover:border-[#6a6a63]"
                    }`}
                  >
                    <div className="flex items-center justify-between">
                      <Icon
                        className={`h-4 w-4 ${active ? "text-[var(--lime)]" : "text-[var(--muted)]"}`}
                      />
                      {active && <Check className="h-3.5 w-3.5 text-[var(--lime)]" />}
                    </div>
                    <p className="mt-2 text-xs font-bold">{item.title}</p>
                    <p className="mt-0.5 text-[11px] text-[var(--muted)]">{item.desc}</p>
                  </button>
                );
              })}
            </div>

            <div className="mt-5 grid gap-4 sm:grid-cols-2">
              <label className="block text-xs font-bold text-[var(--muted)]">
                Name
                <input
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  placeholder="Your name"
                  className="auth-input mt-1.5 px-3.5 py-3 text-base font-normal sm:text-sm"
                  required
                />
              </label>
              <label className="block text-xs font-bold text-[var(--muted)]">
                City
                <input
                  value={city}
                  onChange={(e) => setCity(e.target.value)}
                  placeholder="e.g. Delhi"
                  className="auth-input mt-1.5 px-3.5 py-3 text-base font-normal sm:text-sm"
                  autoFocus
                  required
                />
              </label>
            </div>

            {error && (
              <p className="auth-error mt-4 p-3 text-sm font-medium" role="alert">
                {error}
              </p>
            )}

            <button
              type="submit"
              disabled={saving}
              className="auth-button-primary mt-6 w-full text-sm"
            >
              {saving ? "Saving..." : "Start helping"}
              {!saving && <ArrowRight className="h-4 w-4" />}
            </button>
          </form>
        )}
      </section>
    </main>
  );
}

export default function AuthCallbackPage() {
  return (
    <Suspense
      fallback={
        <main className="auth-page grid min-h-screen place-items-center px-4">
          <Loader2 className="h-8 w-8 animate-spin text-[var(--lime)]" />
        </main>
      }
    >
      <CallbackInner />
    </Suspense>
  );
}
