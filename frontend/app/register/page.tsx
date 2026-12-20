"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { CheckCircle2, ArrowRight, ArrowLeft, HeartHandshake } from "lucide-react";
import { apiFetch } from "../../lib/api";

const stepLabels = ["Account details", "Your role", "Interests", "Avatar", "Welcome"];

const roles = [
  { id: "VOLUNTEER_RUNNER", title: "Volunteer runner", desc: "Pick up and deliver useful supplies" },
  { id: "DONATION_SORTER", title: "Donation helper", desc: "Sort and prepare community donations" },
  { id: "SHELTER_SUPPORT", title: "Shelter support", desc: "Help local shelters coordinate what they need" },
];

const interestsList = [
  "Winter Blanket Drives",
  "Cold-Wave Night Relief",
  "Mid-Route Rerouting",
  "Collection Hub Sorting",
  "Shelter Coordination",
];

const avatars = [
  { id: "runner-fox", label: "Runner Fox", mark: "F", color: "bg-amber-100 text-amber-800" },
  { id: "warm-owl", label: "Warm Owl", mark: "O", color: "bg-blue-100 text-blue-800" },
  { id: "night-ranger", label: "Night Ranger", mark: "N", color: "bg-indigo-100 text-indigo-800" },
  { id: "winter-bear", label: "Winter Bear", mark: "B", color: "bg-rose-100 text-rose-800" },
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
    return `${fallback} The account service route was not found. Check the service configuration.`;
  }
  if (response.status >= 500) {
    return `${fallback} The account service is temporarily unavailable (HTTP ${response.status}). Please try again later.`;
  }
  return `${fallback} (HTTP ${response.status}).`;
}

function requestError(error: unknown, fallback: string) {
  if (error instanceof TypeError && /fetch/i.test(error.message)) {
    return "We couldn't connect to the account service. Check your connection and try again.";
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

export default function RegisterPage() {
  const router = useRouter();
  const [step, setStep] = useState(0);
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [city, setCity] = useState("");
  const [role, setRole] = useState(roles[0].id);
  const [interests, setInterests] = useState<string[]>(["Winter Blanket Drives"]);
  const [avatar, setAvatar] = useState(avatars[0].id);
  const [username, setUsername] = useState("");
  const [confirmationCode, setConfirmationCode] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [accountCreated, setAccountCreated] = useState(false);
  const [emailVerified, setEmailVerified] = useState(false);
  const [profileSaved, setProfileSaved] = useState(false);

  function toggleInterest(item: string) {
    setInterests((prev) =>
      prev.includes(item) ? prev.filter((x) => x !== item) : [...prev, item]
    );
  }

  async function saveProfile(accessToken: string) {
    const profileUsername = username || makeUsername(fullName, email);
    setUsername(profileUsername);
    const response = await apiFetch("/v1/users/profile", {
      method: "POST",
      headers: { Authorization: `Bearer ${accessToken}` },
      body: JSON.stringify({
        full_name: fullName.trim(),
        username: profileUsername,
        city: city.trim(),
        interests,
        contribution_role: role,
        avatar_key: avatar,
      }),
    });
    if (!response.ok) {
      throw new Error(await responseError(response, "Your profile could not be saved."));
    }
    setProfileSaved(true);
    router.replace("/dashboard");
  }

  async function signInAndSaveProfile() {
    const response = await apiFetch("/v1/auth/login", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    });
    if (!response.ok) {
      throw new Error(await responseError(response, "Email verified, but sign-in could not be completed."));
    }
    const body = await response.json();
    const accessToken = body.data.access_token as string;
    localStorage.setItem("blanket-run-token", accessToken);
    await saveProfile(accessToken);
  }

  async function completeRegistration() {
    setSubmitting(true);
    setError("");
    setNotice("");
    try {
      const response = await apiFetch("/v1/auth/register", {
        method: "POST",
        body: JSON.stringify({
          email,
          password,
        }),
      });
      if (!response.ok) {
        throw new Error(await responseError(response, "Registration failed."));
      }
      const body = await response.json();
      setAccountCreated(true);
      setStep(4);
      if (body.data.user_confirmed) {
        setEmailVerified(true);
        await signInAndSaveProfile();
      } else {
        setNotice(`We sent a verification code to ${email}.`);
      }
    } catch (err) {
      setError(requestError(err, "We couldn't complete account setup. Please try again."));
    } finally {
      setSubmitting(false);
    }
  }

  async function verifyEmailAndFinish() {
    setSubmitting(true);
    setError("");
    setNotice("");
    try {
      if (!emailVerified) {
        const response = await apiFetch("/v1/auth/verify-email", {
          method: "POST",
          body: JSON.stringify({ email, confirmation_code: confirmationCode.trim() }),
        });
        if (!response.ok) {
          throw new Error(await responseError(response, "That code could not be verified."));
        }
        setEmailVerified(true);
      }
      await signInAndSaveProfile();
    } catch (err) {
      setError(requestError(err, "We couldn't finish setting up your account."));
    } finally {
      setSubmitting(false);
    }
  }

  async function resendVerificationCode() {
    setSubmitting(true);
    setError("");
    setNotice("");
    try {
      const response = await apiFetch("/v1/auth/resend-verification", {
        method: "POST",
        body: JSON.stringify({ email }),
      });
      if (!response.ok) {
        throw new Error(await responseError(response, "A new code could not be sent."));
      }
      setNotice(`If an unverified account exists, a new code was sent to ${email}.`);
    } catch (err) {
      setError(requestError(err, "A new code could not be sent."));
    } finally {
      setSubmitting(false);
    }
  }

  function continueFromDetails() {
    setError("");
    if (fullName.trim().length < 2) return setError("Enter your full name to continue.");
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email.trim())) return setError("Enter a valid email address.");
    if (password.length < 8) return setError("Use a password with at least 8 characters.");
    if (!city.trim()) return setError("Enter your city to see nearby ways to help.");
    setStep(1);
  }

  function continueFromInterests() {
    setError("");
    if (!interests.length) return setError("Choose at least one interest to continue.");
    setStep(3);
  }

  return (
    <main className="auth-page px-4 py-8 sm:py-10">
      <div className="mx-auto max-w-3xl">
        <div className="flex items-center justify-between">
          <Link href="/" className="flex items-center gap-3">
            <div className="grid h-10 w-10 place-items-center rounded-2xl bg-[var(--lime)] text-[var(--ink)]">
              <HeartHandshake className="h-5 w-5" aria-hidden="true" />
            </div>
            <div>
              <p className="text-sm font-extrabold">Blanket Run</p>
              <p className="hidden text-xs text-[var(--muted)] sm:block">Create your volunteer profile</p>
            </div>
          </Link>
          <div className="flex flex-col items-end gap-2">
            <Link href="/login" className="auth-link whitespace-nowrap text-xs font-semibold">
              <span className="sm:hidden">Sign in</span>
              <span className="hidden sm:inline">Already a member? Sign in</span>
            </Link>
          </div>
        </div>

        <div className="auth-card mt-6 p-4 sm:p-5" aria-label="Registration progress">
          <p className="text-sm font-bold text-[var(--cream)]">
            Step {step + 1} of 5: {stepLabels[step]}
          </p>
          <div
            className="auth-progress-track mt-3 h-2 w-full overflow-hidden rounded-full"
            role="progressbar"
            aria-label="Registration progress"
            aria-valuemin={1}
            aria-valuemax={5}
            aria-valuenow={step + 1}
          >
            <div
              className="auth-progress-fill h-full rounded-full transition-all"
              style={{ width: `${((step + 1) / 5) * 100}%` }}
            />
          </div>
        </div>

        <div className="auth-card mt-6 p-5 sm:p-8">
          {step === 0 && (
            <div>
              <p className="auth-eyebrow">Step 1 · Account details</p>
              <h1 className="mt-1 text-2xl font-extrabold">Create your account</h1>
              <p className="mt-1 text-sm text-[var(--muted)]">
                Add your details so we can connect you with help in your city.
              </p>
              <div className="mt-6 grid gap-4 sm:grid-cols-2">
                <label className="text-xs font-bold text-[var(--muted)]">
                  Full name
                  <input
                    value={fullName}
                    onChange={(e) => setFullName(e.target.value)}
                    autoComplete="name"
                    placeholder="Your full name"
                    className="auth-input mt-1.5 px-3 py-2.5 text-sm"
                    required
                  />
                </label>
                <label className="text-xs font-bold text-[var(--muted)]">
                  Email
                  <input
                    type="email"
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    autoComplete="email"
                    placeholder="you@example.com"
                    className="auth-input mt-1.5 px-3 py-2.5 text-sm"
                    required
                  />
                </label>
                <label className="text-xs font-bold text-[var(--muted)]">
                  Password
                  <input
                    type="password"
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    autoComplete="new-password"
                    minLength={8}
                    placeholder="At least 8 characters"
                    className="auth-input mt-1.5 px-3 py-2.5 text-sm"
                    required
                  />
                </label>
                <label className="text-xs font-bold text-[var(--muted)]">
                  City
                  <input
                    value={city}
                    onChange={(e) => setCity(e.target.value)}
                    autoComplete="address-level2"
                    placeholder="Delhi"
                    className="auth-input mt-1.5 px-3 py-2.5 text-sm"
                  />
                </label>
              </div>
            </div>
          )}

          {step === 1 && (
            <div>
              <p className="auth-eyebrow">Step 2 · Your role</p>
              <h1 className="mt-1 text-2xl font-extrabold">How would you like to help?</h1>
              <p className="mt-1 text-sm text-[var(--muted)]">This helps us suggest relevant activities. Account permissions are assigned separately.</p>
              <div className="mt-5 grid gap-3" role="group" aria-label="Choose your role">
                {roles.map((r) => (
                  <button
                    key={r.id}
                    type="button"
                    onClick={() => setRole(r.id)}
                    aria-pressed={role === r.id}
                    className={`auth-choice w-full p-4 text-left ${
                      role === r.id ? "auth-choice-selected" : ""
                    }`}
                  >
                    <span className="flex items-center justify-between gap-4">
                      <span>
                        <span className="block font-bold">{r.title}</span>
                        <span className="mt-0.5 block text-sm text-[var(--muted)]">
                          {r.desc}
                        </span>
                      </span>
                      {role === r.id && (
                        <CheckCircle2
                          className="h-5 w-5 shrink-0 text-[var(--lime)]"
                          aria-hidden="true"
                        />
                      )}
                    </span>
                  </button>
                ))}
              </div>
            </div>
          )}

          {step === 2 && (
            <div>
              <p className="auth-eyebrow">Step 3 · Your interests</p>
              <h1 className="mt-1 text-2xl font-extrabold">What would you like to help with?</h1>
              <div className="mt-5 flex flex-wrap gap-2.5">
                {interestsList.map((item) => {
                  const selected = interests.includes(item);
                  return (
                    <button
                      key={item}
                      type="button"
                      aria-pressed={selected}
                      onClick={() => toggleInterest(item)}
                      className={`rounded-full border px-4 py-2 text-sm font-semibold transition ${
                        selected
                          ? "border-[var(--lime)] bg-[var(--lime)] text-[var(--ink)]"
                          : "border-[var(--line)] bg-[var(--surface)] text-[var(--cream)] hover:border-[#77766f]"
                      }`}
                    >
                      {item}
                    </button>
                  );
                })}
              </div>
            </div>
          )}

          {step === 3 && (
            <div>
              <p className="auth-eyebrow">Step 4 · Your avatar</p>
              <h1 className="mt-1 text-2xl font-extrabold">Choose a community avatar</h1>
              <p className="mt-1 text-sm text-[var(--muted)]">You can change this later in your profile.</p>
              <div className="mt-5 grid grid-cols-2 gap-3 sm:grid-cols-4">
                {avatars.map((a) => (
                  <button
                    key={a.id}
                    type="button"
                    aria-pressed={avatar === a.id}
                    onClick={() => setAvatar(a.id)}
                    className={`auth-choice p-4 text-center text-sm font-bold ${
                      avatar === a.id ? "auth-choice-selected" : ""
                    }`}
                  >
                    <span className="mx-auto grid h-12 w-12 place-items-center rounded-2xl bg-[var(--lime)] text-lg font-extrabold text-[var(--ink)]">{a.mark}</span>
                    <span className="mt-2 block">{a.label}</span>
                  </button>
                ))}
              </div>
            </div>
          )}

          {step === 4 && (
            <div className="text-center py-4">
              {profileSaved ? (
                <>
                  <CheckCircle2 className="mx-auto h-12 w-12 text-[var(--lime)]" />
                  <h1 className="mt-3 text-2xl font-extrabold">Welcome to Blanket Run, {fullName.split(" ")[0]}!</h1>
                  <p className="mt-2 text-sm text-[var(--muted)]">Your email is verified and your volunteer profile is ready.</p>
                  <Link href="/dashboard" className="auth-button-primary mt-6">Go to your dashboard <ArrowRight className="h-4 w-4" /></Link>
                </>
              ) : emailVerified ? (
                <>
                  <CheckCircle2 className="mx-auto h-12 w-12 text-[var(--lime)]" />
                  <h1 className="mt-3 text-2xl font-extrabold">Email verified</h1>
                  <p className="mt-2 text-sm text-[var(--muted)]">Finish saving your volunteer profile to get started.</p>
                  <button type="button" className="auth-button-primary mt-6" disabled={submitting} onClick={() => void verifyEmailAndFinish()}>
                    {submitting ? "Finishing setup..." : "Finish profile setup"}
                    <ArrowRight className="h-4 w-4" />
                  </button>
                </>
              ) : accountCreated ? (
                <div className="mx-auto max-w-md text-left">
                  <p className="auth-eyebrow text-center">Step 5 · Verify your email</p>
                  <h1 className="mt-1 text-center text-2xl font-extrabold">Check your inbox</h1>
                  <p className="mt-2 text-center text-sm text-[var(--muted)]">Enter the code we sent to <strong className="text-[var(--cream)]">{email}</strong> to activate your account.</p>
                  <label className="mt-6 block text-xs font-bold text-[var(--muted)]">
                    Verification code
                    <input
                      value={confirmationCode}
                      onChange={(event) => setConfirmationCode(event.target.value)}
                      autoComplete="one-time-code"
                      inputMode="numeric"
                      maxLength={20}
                      placeholder="Enter the code from your email"
                      className="auth-input mt-1.5 px-3 py-3 text-center text-lg tracking-[0.2em]"
                    />
                  </label>
                  <button type="button" className="auth-button-primary mt-4 w-full" disabled={submitting || !confirmationCode.trim()} onClick={() => void verifyEmailAndFinish()}>
                    {submitting ? "Verifying..." : "Verify and finish"}
                    <ArrowRight className="h-4 w-4" />
                  </button>
                  <button type="button" className="auth-link mt-4 w-full text-center text-sm font-bold" disabled={submitting} onClick={() => void resendVerificationCode()}>
                    Send a new code
                  </button>
                </div>
              ) : (
                <>
                  <h1 className="text-2xl font-extrabold">Ready to join?</h1>
                  <p className="mt-2 text-sm text-[var(--muted)]">Create your account to continue.</p>
                </>
              )}
            </div>
          )}

          {notice && (
            <p className="auth-notice mt-4 p-3 text-sm font-medium">
              {notice}
            </p>
          )}

          {error && (
            <p className="auth-error mt-4 p-3 text-sm font-medium">
              {error}
            </p>
          )}

          {step < 4 && (
            <div className="mt-8 flex items-center justify-between border-t border-[var(--line)] pt-5">
              <button
                type="button"
                disabled={step === 0}
                onClick={() => setStep((s) => Math.max(0, s - 1))}
                className="auth-button-secondary text-sm disabled:opacity-40"
              >
                <ArrowLeft className="h-4 w-4" />
                Back
              </button>
              {step < 3 ? (
                <button
                  type="button"
                  onClick={() => {
                    if (step === 0) continueFromDetails();
                    else if (step === 2) continueFromInterests();
                    else setStep((s) => s + 1);
                  }}
                  className="auth-button-primary text-sm"
                >
                  Continue
                  <ArrowRight className="h-4 w-4" />
                </button>
              ) : (
                <button
                  type="button"
                  disabled={submitting || !email || !password || !fullName || !city.trim()}
                  onClick={() => void completeRegistration()}
                  className="auth-button-primary text-sm"
                >
                  {submitting ? "Creating account..." : "Finish & Create Account"}
                </button>
              )}
            </div>
          )}
        </div>
      </div>
    </main>
  );
}
