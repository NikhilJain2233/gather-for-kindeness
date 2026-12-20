"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import {
  ArrowLeft,
  ArrowRight,
  Check,
  CheckCircle2,
  Compass,
  Eye,
  EyeOff,
  MailCheck,
  PackagePlus,
  Truck,
} from "lucide-react";
import { apiFetch } from "../../lib/api";
import GoogleSignInButton from "../components/GoogleSignInButton";
import { ZariaMark } from "../components/ZariaLogo";

type ContributionRole = "VOLUNTEER_RUNNER" | "DONATION_SORTER" | "SHELTER_SUPPORT";

interface IntentOption {
  id: ContributionRole;
  title: string;
  desc: string;
  nextPath: string;
  nextLabel: string;
  icon: typeof Truck;
}

const INTENTS: IntentOption[] = [
  {
    id: "VOLUNTEER_RUNNER",
    title: "Deliver blankets",
    desc: "Claim bundles and complete pickup/drop-off runs.",
    nextPath: "/dispatch",
    nextLabel: "Opens Dispatch Board",
    icon: Truck,
  },
  {
    id: "DONATION_SORTER",
    title: "Donate or run a hub",
    desc: "Register donated bundles and prepare pickups.",
    nextPath: "/donor/new",
    nextLabel: "Opens New Donation",
    icon: PackagePlus,
  },
  {
    id: "SHELTER_SUPPORT",
    title: "Coordinate a shelter",
    desc: "Post urgent blanket needs and track incoming runs.",
    nextPath: "/shelters",
    nextLabel: "Opens Shelters & Triage",
    icon: Compass,
  },
];

async function responseError(response: Response, fallback: string) {
  const body = await response.json().catch(() => null);
  const message =
    body?.error?.message ??
    (typeof body?.error === "string" ? body.error : null) ??
    body?.detail ??
    body?.message;
  if (typeof message === "string" && message.trim()) return message;

  if (response.status === 404) {
    return `${fallback} The authentication endpoint could not be found.`;
  }
  if (response.status >= 500) {
    return `${fallback} The authentication service returned HTTP ${response.status}. Please try again shortly.`;
  }
  return `${fallback} (HTTP ${response.status}).`;
}

function requestError(error: unknown, fallback: string) {
  if (error instanceof TypeError && /fetch/i.test(error.message)) {
    return "Unable to reach the authentication service. Check your connection and try again.";
  }
  return error instanceof Error ? error.message : fallback;
}

function makeUsername(fullName: string, email: string) {
  const seed = (fullName || email.split("@")[0])
    .toLowerCase()
    .replace(/[^a-z0-9._-]+/g, ".")
    .replace(/^[^a-z0-9]+/, "")
    .slice(0, 20);
  return `${seed || "helper"}-${crypto.randomUUID().slice(0, 6)}`;
}

function getPasswordChecks(password: string) {
  return [
    { id: "len", label: "10+ characters", met: password.length >= 10 },
    { id: "upper", label: "Uppercase letter", met: /[A-Z]/.test(password) },
    { id: "lower", label: "Lowercase letter", met: /[a-z]/.test(password) },
    { id: "num", label: "Number", met: /\d/.test(password) },
    { id: "sym", label: "Symbol", met: /[^A-Za-z0-9]/.test(password) },
  ];
}

export default function RegisterPage() {
  const router = useRouter();
  const [stage, setStage] = useState<"details" | "verify" | "done">("details");
  const [role, setRole] = useState<ContributionRole>("VOLUNTEER_RUNNER");
  const [fullName, setFullName] = useState("");
  const [city, setCity] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [username, setUsername] = useState("");
  const [confirmationCode, setConfirmationCode] = useState("");
  const [deliveryTarget, setDeliveryTarget] = useState("");
  const [resendCooldown, setResendCooldown] = useState(0);
  const [submitting, setSubmitting] = useState(false);
  const [emailVerified, setEmailVerified] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  useEffect(() => {
    if (resendCooldown <= 0) return;
    const timer = window.setInterval(() => {
      setResendCooldown((seconds) => Math.max(0, seconds - 1));
    }, 1000);
    return () => window.clearInterval(timer);
  }, [resendCooldown]);

  const selectedIntent = INTENTS.find((item) => item.id === role) ?? INTENTS[0];
  const passwordChecks = getPasswordChecks(password);
  const passwordValid = passwordChecks.every((check) => check.met);
  const isDuplicateAccount = /already exists|already registered|usernameexists/i.test(error);

  async function saveProfileAndRedirect(accessToken: string) {
    const profileUsername = username || makeUsername(fullName, email);
    setUsername(profileUsername);
    const response = await apiFetch("/v1/users/profile", {
      method: "POST",
      headers: { Authorization: `Bearer ${accessToken}` },
      body: JSON.stringify({
        full_name: fullName.trim(),
        username: profileUsername,
        city: city.trim(),
        interests: [],
        contribution_role: role,
      }),
    });
    if (!response.ok) {
      throw new Error(await responseError(response, "Your profile could not be saved."));
    }
    setStage("done");
    router.replace(selectedIntent.nextPath);
  }

  async function signInAndSaveProfile() {
    const response = await apiFetch("/v1/auth/login", {
      method: "POST",
      body: JSON.stringify({ email: email.trim(), password }),
    });
    if (!response.ok) {
      throw new Error(
        await responseError(response, "Email verified, but sign-in could not be completed.")
      );
    }
    const body = await response.json();
    const accessToken = body.data.access_token as string;
    localStorage.setItem("blanket-run-token", accessToken);
    await saveProfileAndRedirect(accessToken);
  }

  async function handleCreateAccount(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    setNotice("");

    const trimmedName = fullName.trim();
    const trimmedEmail = email.trim();
    const trimmedCity = city.trim();

    if (trimmedName.length < 2) {
      setError("Enter your full name (at least 2 characters).");
      return;
    }
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(trimmedEmail)) {
      setError("Enter a valid email address.");
      return;
    }
    if (!trimmedCity) {
      setError("Enter your city so we can show relevant nearby needs.");
      return;
    }
    if (!passwordValid) {
      setError("Meet all five password requirements before creating your account.");
      return;
    }

    setSubmitting(true);
    try {
      const response = await apiFetch("/v1/auth/register", {
        method: "POST",
        body: JSON.stringify({
          email: trimmedEmail,
          password,
        }),
      });
      if (!response.ok) {
        throw new Error(await responseError(response, "Could not create your account."));
      }
      const body = await response.json();
      setDeliveryTarget(body.data?.code_delivery_destination || trimmedEmail);

      if (body.data?.user_confirmed) {
        setEmailVerified(true);
        await signInAndSaveProfile();
        return;
      }

      setStage("verify");
      setResendCooldown(30);
      setNotice(`Verification code sent to ${body.data?.code_delivery_destination || trimmedEmail}.`);
    } catch (err) {
      setError(requestError(err, "We could not complete account creation. Please try again."));
    } finally {
      setSubmitting(false);
    }
  }

  async function handleVerify(event?: React.FormEvent<HTMLFormElement>) {
    event?.preventDefault();
    setSubmitting(true);
    setError("");
    setNotice("");
    try {
      if (!emailVerified) {
        const response = await apiFetch("/v1/auth/verify-email", {
          method: "POST",
          body: JSON.stringify({
            email: email.trim(),
            confirmation_code: confirmationCode.trim(),
          }),
        });
        if (!response.ok) {
          throw new Error(await responseError(response, "That verification code was not accepted."));
        }
        setEmailVerified(true);
      }
      await signInAndSaveProfile();
    } catch (err) {
      setError(requestError(err, "We could not finish setting up your account."));
    } finally {
      setSubmitting(false);
    }
  }

  async function handleResend() {
    if (resendCooldown > 0) return;
    setSubmitting(true);
    setError("");
    setNotice("");
    try {
      const response = await apiFetch("/v1/auth/resend-verification", {
        method: "POST",
        body: JSON.stringify({ email: email.trim() }),
      });
      if (!response.ok) {
        throw new Error(await responseError(response, "A new code could not be sent."));
      }
      setResendCooldown(30);
      setNotice(`If an unverified account exists for ${email.trim()}, a new code was sent.`);
    } catch (err) {
      setError(requestError(err, "A new code could not be sent."));
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <main className="auth-page min-h-screen px-4 py-6 sm:py-10">
      <div className="mx-auto max-w-2xl">
        {/* Consistent Header */}
        <header className="flex items-center justify-between gap-4">
          <Link href="/" className="inline-flex items-center gap-2.5">
            <span className="grid h-10 w-10 place-items-center rounded-2xl bg-[var(--lime)] text-[var(--ink)]">
              <ZariaMark className="h-7 w-7" />
            </span>
            <span>
              <span className="block text-sm font-extrabold leading-tight">Zaria</span>
              <span className="hidden text-xs text-[var(--muted)] sm:block">
                Winter Relief Dispatch
              </span>
            </span>
          </Link>
          <Link href="/login" className="auth-link whitespace-nowrap text-xs font-bold sm:text-sm">
            Already have an account? Sign in
          </Link>
        </header>

        {/* Compact 2-step indicator */}
        <div className="mt-6 flex items-center gap-3 text-xs font-bold">
          <span
            className={`inline-flex items-center gap-1.5 rounded-full px-3 py-1 ${
              stage === "details"
                ? "bg-[var(--lime)] text-[var(--ink)]"
                : "bg-[#1f2b14] text-[var(--lime)]"
            }`}
          >
            {stage === "details" ? "1" : <Check className="h-3.5 w-3.5" />}
            Account & role
          </span>
          <span className="h-px flex-1 bg-[var(--line)]" aria-hidden="true" />
          <span
            className={`inline-flex items-center gap-1.5 rounded-full px-3 py-1 ${
              stage === "verify"
                ? "bg-[var(--lime)] text-[var(--ink)]"
                : stage === "done"
                  ? "bg-[#1f2b14] text-[var(--lime)]"
                  : "bg-[var(--surface-raised)] text-[var(--muted)]"
            }`}
          >
            {stage === "done" ? <Check className="h-3.5 w-3.5" /> : "2"}
            Verify email
          </span>
        </div>

        <section className="auth-card mt-5 p-5 sm:p-8">
          {stage === "details" && (
            <form onSubmit={(e) => void handleCreateAccount(e)} noValidate>
              <h1 className="text-2xl font-bold tracking-tight sm:text-3xl">
                Get started in 30 seconds
              </h1>
              <p className="mt-1.5 text-sm text-[var(--muted)]">
                Pick how you want to help and continue with Google or email.
              </p>

              {/* Functional Intent Selector */}
              <fieldset className="mt-6">
                <legend className="text-xs font-bold uppercase tracking-wider text-[var(--muted)]">
                  How are you helping today?
                </legend>
                <div className="mt-2.5 grid gap-2.5 sm:grid-cols-3">
                  {INTENTS.map((item) => {
                    const Icon = item.icon;
                    const active = role === item.id;
                    return (
                      <button
                        key={item.id}
                        type="button"
                        onClick={() => setRole(item.id)}
                        aria-pressed={active}
                        className={`flex flex-col rounded-2xl border p-3.5 text-left transition ${
                          active
                            ? "border-[var(--lime)] bg-[#1c2615] text-[var(--cream)]"
                            : "border-[var(--line)] bg-[#0f0f0f] text-[var(--cream)] hover:border-[#6a6a63]"
                        }`}
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span
                            className={`grid h-8 w-8 place-items-center rounded-xl ${
                              active
                                ? "bg-[var(--lime)] text-[var(--ink)]"
                                : "bg-[var(--surface-raised)] text-[var(--muted)]"
                            }`}
                          >
                            <Icon className="h-4 w-4" />
                          </span>
                          {active && <Check className="h-4 w-4 text-[var(--lime)]" />}
                        </div>
                        <span className="mt-3 text-sm font-bold leading-snug">{item.title}</span>
                        <span className="mt-1 text-xs leading-relaxed text-[var(--muted)]">
                          {item.desc}
                        </span>
                        <span className="mt-2.5 text-[11px] font-semibold text-[var(--lime)]">
                          {item.nextLabel}
                        </span>
                      </button>
                    );
                  })}
                </div>
              </fieldset>

              {/* Instant Google SSO */}
              <div className="mt-6">
                <GoogleSignInButton
                  intent={role}
                  label="Continue with Google"
                  onError={setError}
                />
              </div>

              <div className="my-5 flex items-center gap-3 text-[11px] font-semibold uppercase tracking-wider text-[var(--muted)]">
                <span className="h-px flex-1 bg-[var(--line)]" />
                <span>or create with email</span>
                <span className="h-px flex-1 bg-[var(--line)]" />
              </div>

              {/* Compact 4-field Form */}
              <div className="grid gap-4 sm:grid-cols-2">
                <label className="block text-xs font-bold text-[var(--muted)]">
                  Full name
                  <input
                    value={fullName}
                    onChange={(e) => setFullName(e.target.value)}
                    autoComplete="name"
                    placeholder="Priya Sharma"
                    className="auth-input mt-1.5 px-3.5 py-3 text-base font-normal sm:text-sm"
                    required
                  />
                </label>

                <label className="block text-xs font-bold text-[var(--muted)]">
                  City
                  <input
                    value={city}
                    onChange={(e) => setCity(e.target.value)}
                    autoComplete="address-level2"
                    placeholder="e.g. Delhi"
                    className="auth-input mt-1.5 px-3.5 py-3 text-base font-normal sm:text-sm"
                    required
                  />
                </label>

                <label className="block text-xs font-bold text-[var(--muted)] sm:col-span-2">
                  Email
                  <input
                    type="email"
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    autoComplete="email"
                    placeholder="you@example.com"
                    className="auth-input mt-1.5 px-3.5 py-3 text-base font-normal sm:text-sm"
                    required
                  />
                </label>

                <label className="block text-xs font-bold text-[var(--muted)] sm:col-span-2">
                  Password
                  <div className="relative mt-1.5">
                    <input
                      type={showPassword ? "text" : "password"}
                      value={password}
                      onChange={(e) => setPassword(e.target.value)}
                      autoComplete="new-password"
                      placeholder="Create a strong password"
                      className="auth-input py-3 pl-3.5 pr-11 text-base font-normal sm:text-sm"
                      required
                    />
                    <button
                      type="button"
                      onClick={() => setShowPassword((value) => !value)}
                      className="absolute right-3 top-1/2 -translate-y-1/2 rounded-md p-1 text-[var(--muted)] hover:text-[var(--cream)]"
                      aria-label={showPassword ? "Hide password" : "Show password"}
                    >
                      {showPassword ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                    </button>
                  </div>

                  {/* Live Cognito Password Policy Checklist */}
                  <ul className="mt-2.5 flex flex-wrap gap-x-3 gap-y-1.5" aria-live="polite">
                    {passwordChecks.map((check) => (
                      <li
                        key={check.id}
                        className={`inline-flex items-center gap-1 text-[11px] font-semibold ${
                          check.met ? "text-[var(--lime)]" : "text-[var(--muted)]"
                        }`}
                      >
                        <Check
                          className={`h-3 w-3 ${check.met ? "opacity-100" : "opacity-35"}`}
                        />
                        {check.label}
                      </li>
                    ))}
                  </ul>
                </label>
              </div>

              {error && (
                <div className="auth-error mt-5 p-3 text-sm font-medium" role="alert">
                  <p>{error}</p>
                  {isDuplicateAccount && (
                    <Link href="/login" className="mt-1.5 inline-block underline">
                      Sign in instead
                    </Link>
                  )}
                </div>
              )}

              <button
                type="submit"
                disabled={submitting}
                className="auth-button-primary mt-6 w-full text-sm"
              >
                {submitting ? "Creating account..." : "Create account & continue"}
                {!submitting && <ArrowRight className="h-4 w-4" />}
              </button>

              <p className="mt-4 text-center text-xs text-[var(--muted)]">
                Just exploring?{" "}
                <Link href="/explore" className="auth-link font-semibold">
                  View live relief map without an account
                </Link>
              </p>
            </form>
          )}

          {stage === "verify" && (
            <form onSubmit={(e) => void handleVerify(e)} className="mx-auto max-w-md py-2">
              <div className="mx-auto grid h-12 w-12 place-items-center rounded-2xl bg-[#1f2b14] text-[var(--lime)]">
                <MailCheck className="h-6 w-6" />
              </div>
              <h1 className="mt-4 text-center text-2xl font-bold">Verify your email</h1>
              <p className="mt-2 text-center text-sm text-[var(--muted)]">
                {emailVerified
                  ? "Email confirmed. Click below to finish saving your profile."
                  : (
                    <>
                      Enter the code sent to{" "}
                      <strong className="text-[var(--cream)]">{deliveryTarget || email}</strong>.
                      After verifying, you will land on{" "}
                      <strong className="text-[var(--lime)]">{selectedIntent.nextPath}</strong>.
                    </>
                  )}
              </p>

              {!emailVerified && (
                <label className="mt-6 block text-xs font-bold text-[var(--muted)]">
                  Verification code
                  <input
                    value={confirmationCode}
                    onChange={(event) => setConfirmationCode(event.target.value)}
                    autoComplete="one-time-code"
                    inputMode="numeric"
                    maxLength={20}
                    placeholder="123456"
                    className="auth-input mt-1.5 px-3 py-3 text-center text-xl font-bold tracking-[0.25em]"
                    autoFocus
                    required
                  />
                </label>
              )}

              {notice && (
                <p className="auth-notice mt-4 p-3 text-xs font-medium" role="status">
                  {notice}
                </p>
              )}

              {error && (
                <p className="auth-error mt-4 p-3 text-sm font-medium" role="alert">
                  {error}
                </p>
              )}

              <button
                type="submit"
                disabled={submitting || (!emailVerified && !confirmationCode.trim())}
                className="auth-button-primary mt-5 w-full text-sm"
              >
                {submitting
                  ? emailVerified
                    ? "Saving profile..."
                    : "Verifying..."
                  : emailVerified
                    ? "Finish & continue"
                    : "Verify & continue"}
                {!submitting && <ArrowRight className="h-4 w-4" />}
              </button>

              <div className="mt-5 flex flex-wrap items-center justify-between gap-3 border-t border-[var(--line)] pt-4 text-xs">
                <button
                  type="button"
                  onClick={() => {
                    setStage("details");
                    setError("");
                    setNotice("");
                  }}
                  disabled={submitting || emailVerified}
                  className="inline-flex items-center gap-1.5 font-semibold text-[var(--muted)] hover:text-[var(--cream)] disabled:opacity-40"
                >
                  <ArrowLeft className="h-3.5 w-3.5" />
                  Use a different email
                </button>
                {!emailVerified && (
                  <button
                    type="button"
                    onClick={() => void handleResend()}
                    disabled={submitting || resendCooldown > 0}
                    className="auth-link font-bold disabled:text-[var(--muted)] disabled:no-underline"
                  >
                    {resendCooldown > 0 ? `Resend code in ${resendCooldown}s` : "Resend code"}
                  </button>
                )}
              </div>
            </form>
          )}

          {stage === "done" && (
            <div className="py-6 text-center">
              <CheckCircle2 className="mx-auto h-12 w-12 text-[var(--lime)]" />
              <h1 className="mt-3 text-2xl font-bold">
                Welcome, {fullName.trim().split(" ")[0] || "neighbor"}
              </h1>
              <p className="mt-2 text-sm text-[var(--muted)]">
                Your profile is ready. Taking you to {selectedIntent.nextPath}...
              </p>
              <Link href={selectedIntent.nextPath} className="auth-button-primary mt-6 text-sm">
                Continue now
                <ArrowRight className="h-4 w-4" />
              </Link>
            </div>
          )}
        </section>
      </div>
    </main>
  );
}
