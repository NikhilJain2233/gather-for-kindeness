"use client";

export type ContributionIntent =
  | "VOLUNTEER_RUNNER"
  | "DONATION_SORTER"
  | "SHELTER_SUPPORT";

const PKCE_STORAGE_KEY = "blanket-run-oauth-pkce";

interface StoredPkceState {
  state: string;
  codeVerifier: string;
  redirectUri: string;
  intent?: ContributionIntent;
}

export interface TokenExchangeResult {
  accessToken: string;
  idToken?: string;
  intent?: ContributionIntent;
}

function getCognitoConfig() {
  const rawDomain = (process.env.NEXT_PUBLIC_COGNITO_DOMAIN ?? "").trim();
  const domain = rawDomain.replace(/^https?:\/\//i, "").replace(/\/+$/, "");
  const clientId = (process.env.NEXT_PUBLIC_COGNITO_CLIENT_ID ?? "").trim();
  return { domain, clientId };
}

export function isGoogleSsoConfigured(): boolean {
  const { domain, clientId } = getCognitoConfig();
  return Boolean(domain && clientId);
}

function toBase64Url(bytes: Uint8Array): string {
  let binary = "";
  for (let i = 0; i < bytes.length; i += 1) {
    binary += String.fromCharCode(bytes[i]);
  }
  return btoa(binary).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}

function randomBase64Url(byteLength: number): string {
  const bytes = new Uint8Array(byteLength);
  crypto.getRandomValues(bytes);
  return toBase64Url(bytes);
}

async function sha256Base64Url(value: string): Promise<string> {
  const data = new TextEncoder().encode(value);
  const digest = await crypto.subtle.digest("SHA-256", data);
  return toBase64Url(new Uint8Array(digest));
}

export async function startGoogleSignIn(intent?: ContributionIntent): Promise<void> {
  const { domain, clientId } = getCognitoConfig();
  if (!domain || !clientId) {
    throw new Error("Google sign-in is not configured for this environment yet.");
  }

  const state = randomBase64Url(24);
  const codeVerifier = randomBase64Url(64);
  const codeChallenge = await sha256Base64Url(codeVerifier);
  const redirectUri = `${window.location.origin}/auth/callback`;

  const stored: StoredPkceState = {
    state,
    codeVerifier,
    redirectUri,
    intent,
  };
  sessionStorage.setItem(PKCE_STORAGE_KEY, JSON.stringify(stored));

  const params = new URLSearchParams({
    response_type: "code",
    client_id: clientId,
    redirect_uri: redirectUri,
    scope: "openid email profile",
    state,
    code_challenge: codeChallenge,
    code_challenge_method: "S256",
    identity_provider: "Google",
  });

  window.location.assign(`https://${domain}/oauth2/authorize?${params.toString()}`);
}

export async function exchangeCodeForTokens(
  code: string,
  returnedState: string
): Promise<TokenExchangeResult> {
  const { domain, clientId } = getCognitoConfig();
  if (!domain || !clientId) {
    throw new Error("Google sign-in is not configured for this environment yet.");
  }

  const rawStored = sessionStorage.getItem(PKCE_STORAGE_KEY);
  sessionStorage.removeItem(PKCE_STORAGE_KEY);
  if (!rawStored) {
    throw new Error("Sign-in session expired. Please try continuing with Google again.");
  }

  let stored: StoredPkceState;
  try {
    stored = JSON.parse(rawStored) as StoredPkceState;
  } catch {
    throw new Error("Invalid sign-in session. Please try again.");
  }

  if (!returnedState || stored.state !== returnedState) {
    throw new Error("Sign-in state mismatch. Please restart Google sign-in.");
  }

  const body = new URLSearchParams({
    grant_type: "authorization_code",
    client_id: clientId,
    code,
    redirect_uri: stored.redirectUri,
    code_verifier: stored.codeVerifier,
  });

  const response = await fetch(`https://${domain}/oauth2/token`, {
    method: "POST",
    headers: { "Content-Type": "application/x-www-form-urlencoded" },
    body: body.toString(),
  });
  const payload = (await response.json().catch(() => null)) as
    | { access_token?: string; id_token?: string; error?: string; error_description?: string }
    | null;

  if (!response.ok || !payload?.access_token) {
    throw new Error(
      payload?.error_description ??
        payload?.error ??
        "Could not complete Google token exchange. Please try again."
    );
  }

  return {
    accessToken: payload.access_token,
    idToken: payload.id_token,
    intent: stored.intent,
  };
}

export function decodeDisplayClaims(idToken?: string): {
  name?: string;
  email?: string;
} {
  if (!idToken) return {};
  try {
    const parts = idToken.split(".");
    if (parts.length < 2) return {};
    const base64 = parts[1].replace(/-/g, "+").replace(/_/g, "/");
    const padded = base64 + "=".repeat((4 - (base64.length % 4)) % 4);
    const json = JSON.parse(atob(padded)) as {
      name?: unknown;
      given_name?: unknown;
      email?: unknown;
    };
    const name =
      typeof json.name === "string" && json.name.trim()
        ? json.name.trim()
        : typeof json.given_name === "string" && json.given_name.trim()
          ? json.given_name.trim()
          : undefined;
    const email =
      typeof json.email === "string" && json.email.trim()
        ? json.email.trim()
        : undefined;
    return { name, email };
  } catch {
    return {};
  }
}

export function intentToPath(intent?: ContributionIntent | string | null): string {
  if (intent === "DONATION_SORTER") return "/donor/new";
  if (intent === "SHELTER_SUPPORT") return "/shelters";
  if (intent === "VOLUNTEER_RUNNER") return "/dispatch";
  return "/dashboard";
}
