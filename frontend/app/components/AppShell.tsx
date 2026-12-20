"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import type { LucideIcon } from "lucide-react";
import {
  ArrowRight,
  Bell,
  Compass,
  Flame,
  HeartHandshake,
  Home,
  LogOut,
  MapPin,
  Menu,
  QrCode,
  Search,
  ShieldCheck,
  Truck,
  User,
  X,
} from "lucide-react";
import { apiFetch } from "../../lib/api";
import { fetchMyRuns } from "../../lib/dispatch";

interface UserProfile {
  full_name?: string | null;
  email?: string | null;
  city?: string | null;
  platform_roles?: string[];
}

interface DispatchNotice {
  kind: "route" | "error";
  title: string;
  message: string;
  runId?: string;
}

interface RunSnapshot {
  status: string;
  shelter_need_id: string;
  shelter_name: string;
  suggested_reroute_need_id: string | null;
}

interface NavigationItem {
  href: string;
  label: string;
  icon: LucideIcon;
  badge?: string;
}

const mainLinks: NavigationItem[] = [
  { href: "/dashboard", label: "Dashboard", icon: Home },
  { href: "/dispatch", label: "Missions & Dispatch", icon: Truck, badge: "Live" },
  { href: "/explore", label: "Explore Map", icon: MapPin },
  { href: "/shelters", label: "Shelters & Triage", icon: Compass },
  { href: "/donor", label: "Donations", icon: HeartHandshake },
  { href: "/scan", label: "Scan QR", icon: QrCode },
];

const personalLinks: NavigationItem[] = [
  { href: "/volunteer", label: "Nearby Pickups", icon: Flame },
  { href: "/mission-complete", label: "Completed Runs", icon: ShieldCheck },
];

function Brand() {
  return (
    <span className="app-brand">
      <span className="app-brand-mark" aria-hidden="true">
        <HeartHandshake className="h-5 w-5" />
      </span>
      <span>
        <span className="app-brand-name block">Blanket Run</span>
        <span className="app-brand-caption block">Winter Relief Dispatch</span>
      </span>
    </span>
  );
}

export default function AppShell({
  children,
  onSearch,
  wideContent = false,
}: {
  children: React.ReactNode;
  onSearch?: (query: string) => void;
  wideContent?: boolean;
}) {
  const pathname = usePathname();
  const router = useRouter();
  const [hasToken, setHasToken] = useState(false);
  const [userName, setUserName] = useState("");
  const [userCity, setUserCity] = useState("");
  const [userRole, setUserRole] = useState("");
  const [profileLoaded, setProfileLoaded] = useState(false);
  const [profileUnavailable, setProfileUnavailable] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);
  const [searchQuery, setSearchQuery] = useState("");
  const [trackingActive, setTrackingActive] = useState(false);
  const [dispatchNotice, setDispatchNotice] = useState<DispatchNotice | null>(null);
  const [timeGreeting, setTimeGreeting] = useState("Welcome");
  const previousRunsRef = useRef<Map<string, RunSnapshot> | null>(null);
  const pollingErrorRef = useRef(false);

  useEffect(() => {
    const hour = new Date().getHours();
    // The greeting is derived from the browser's local time after hydration.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setTimeGreeting(hour < 12 ? "Good morning" : hour < 17 ? "Good afternoon" : "Good evening");
  }, []);

  useEffect(() => {
    const token = localStorage.getItem("blanket-run-token");
    // Hydrate client-only authentication state before requesting the profile.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setHasToken(Boolean(token));
    setProfileLoaded(!token);
    setProfileUnavailable(false);
    if (!token) return;

    apiFetch("/v1/users/me")
      .then(async (response) => {
        if (!response.ok) {
          throw new Error(`Profile request failed (${response.status}).`);
        }
        const body = await response.json();
        const profile = body?.data as UserProfile | undefined;
        if (profile?.full_name) {
          setUserName(profile.full_name);
        } else if (profile?.email) {
          setUserName(profile.email.split("@")[0]);
        }
        setUserCity(profile?.city ?? "");
        setUserRole(profile?.platform_roles?.[0]?.replaceAll("_", " ").toLowerCase() ?? "");
      })
      .catch(() => setProfileUnavailable(true))
      .finally(() => setProfileLoaded(true));
  }, [pathname]);

  useEffect(() => {
    previousRunsRef.current = null;
    pollingErrorRef.current = false;
    if (!hasToken) return;

    let cancelled = false;
    let polling = false;

    async function checkForRouteChanges() {
      if (polling) return;
      polling = true;
      try {
        const runs = await fetchMyRuns();
        if (cancelled) return;
        setTrackingActive(
          runs.some((run) => run.status === "IN_TRANSIT" || run.status === "REROUTE_NEEDED")
        );

        const previousRuns = previousRunsRef.current;
        if (previousRuns) {
          const notices: DispatchNotice[] = [];
          for (const run of runs) {
            const previous = previousRuns.get(run.run_id);
            if (!previous) {
              if (run.status === "REROUTE_NEEDED") {
                notices.push({
                  kind: "route",
                  title: "Destination changed during delivery",
                  message: `Review the new destination for run #${run.run_id.slice(0, 8)}.`,
                  runId: run.run_id,
                });
              }
              continue;
            }

            if (
              run.status === "REROUTE_NEEDED" &&
              previous.shelter_need_id !== run.shelter_need_id
            ) {
              notices.push({
                kind: "route",
                title: "Delivery destination changed",
                message: `Run #${run.run_id.slice(0, 8)} is now headed to ${run.shelter_name}.`,
                runId: run.run_id,
              });
            } else if (
              run.status === "REROUTE_NEEDED" &&
              previous.status !== "REROUTE_NEEDED"
            ) {
              notices.push({
                kind: "route",
                title: "Mid-route change needs attention",
                message: `A shelter need changed for run #${run.run_id.slice(0, 8)}. Review its suggested destination.`,
                runId: run.run_id,
              });
            } else if (
              run.status === "REROUTE_NEEDED" &&
              run.suggested_reroute_need_id &&
              previous.suggested_reroute_need_id !== run.suggested_reroute_need_id
            ) {
              notices.push({
                kind: "route",
                title: "New destination suggested",
                message: `A new destination is available for run #${run.run_id.slice(0, 8)}.`,
                runId: run.run_id,
              });
            }
          }

          if (notices.length === 1) {
            setDispatchNotice(notices[0]);
          } else if (notices.length > 1) {
            setDispatchNotice({
              kind: "route",
              title: "Delivery updates",
              message: `${notices.length} delivery routes need your attention.`,
            });
          }
        }

        const nextSnapshots = new Map<string, RunSnapshot>();
        for (const run of runs) {
          nextSnapshots.set(run.run_id, {
            status: run.status,
            shelter_need_id: run.shelter_need_id,
            shelter_name: run.shelter_name,
            suggested_reroute_need_id: run.suggested_reroute_need_id,
          });
        }
        previousRunsRef.current = nextSnapshots;
        pollingErrorRef.current = false;
        setDispatchNotice((current) => (current?.kind === "error" ? null : current));
      } catch (error) {
        if (!cancelled && !pollingErrorRef.current) {
          setDispatchNotice({
            kind: "error",
            title: "Delivery alerts unavailable",
            message:
              error instanceof Error
                ? `Couldn’t check delivery updates: ${error.message}`
                : "Couldn’t check delivery updates. Open the mid-route page to refresh.",
          });
          pollingErrorRef.current = true;
        }
      } finally {
        polling = false;
      }
    }

    void checkForRouteChanges();
    const intervalId = window.setInterval(() => {
      if (document.visibilityState === "visible") void checkForRouteChanges();
    }, 15_000);

    return () => {
      cancelled = true;
      window.clearInterval(intervalId);
    };
  }, [hasToken]);

  useEffect(() => {
    if (!mobileOpen) return;
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") setMobileOpen(false);
    };
    document.addEventListener("keydown", handleKeyDown);
    document.body.style.overflow = "hidden";
    return () => {
      document.removeEventListener("keydown", handleKeyDown);
      document.body.style.overflow = "";
    };
  }, [mobileOpen]);

  function signOut() {
    localStorage.removeItem("blanket-run-token");
    setHasToken(false);
    setDispatchNotice(null);
    setTrackingActive(false);
    setUserName("");
    setUserCity("");
    setUserRole("");
    router.push("/login");
  }

  const firstName = userName.split(" ")[0];
  const initials = userName
    .split(" ")
    .map((part) => part[0])
    .join("")
    .slice(0, 2)
    .toUpperCase();
  const profileSubtitle = !hasToken
    ? "Sign in to view your profile"
    : profileLoaded
      ? profileUnavailable
        ? "Profile unavailable"
        : userCity || userRole || "Profile details unavailable"
      : "Loading profile…";
  const liveTrackingLink: NavigationItem = {
    href: "/live-tracking",
    label: "Live Tracking",
    icon: MapPin,
    badge: trackingActive ? "Live" : undefined,
  };
  const visibleMainLinks = [mainLinks[0], liveTrackingLink, ...mainLinks.slice(1)];
  const activePage = [...visibleMainLinks, ...personalLinks].find(
    (item) => pathname === item.href || pathname.startsWith(`${item.href}/`)
  );
  const pageTitle = activePage?.label ?? "Winter Relief Dispatch";

  function renderLinks(items: NavigationItem[]) {
    return items.map(({ href, label, icon: Icon, badge }) => {
      const active = pathname === href || pathname.startsWith(`${href}/`);
      return (
        <Link
          key={href}
          href={href}
          onClick={() => setMobileOpen(false)}
          aria-current={active ? "page" : undefined}
          className={`app-nav-link ${active ? "is-active" : ""}`}
        >
          <span className="app-nav-link-label">
            <Icon className="h-4 w-4" aria-hidden="true" />
            <span>{label}</span>
          </span>
          {badge && <span className="app-nav-badge">{badge}</span>}
        </Link>
      );
    });
  }

  function renderAuthAction() {
    return hasToken ? (
      <button type="button" onClick={signOut} className="app-signout-button">
        <LogOut className="h-4 w-4" aria-hidden="true" />
        Sign out
      </button>
    ) : (
      <Link href="/login" onClick={() => setMobileOpen(false)} className="app-auth-link">
        <User className="h-4 w-4" aria-hidden="true" />
        Sign in
      </Link>
    );
  }

  return (
    <div className="app-shell">
      <aside className="app-sidebar" aria-label="Sidebar navigation">
        <div>
          <Link href="/" aria-label="Blanket Run home" className="app-brand">
            <span className="app-brand-mark" aria-hidden="true">
              <HeartHandshake className="h-5 w-5" />
            </span>
            <span>
              <span className="app-brand-name block">Blanket Run</span>
              <span className="app-brand-caption block">Winter Relief Dispatch</span>
            </span>
          </Link>

          <div className="app-profile-card">
            <div className="app-profile-avatar" aria-hidden="true">
              {initials || <User className="h-4 w-4" />}
            </div>
            <div className="app-profile-copy">
              <strong>{userName || (hasToken ? "Your profile" : "Guest")}</strong>
              <span>{profileSubtitle}</span>
            </div>
          </div>

          <nav className="app-nav-section" aria-label="Main navigation">
            <p className="app-nav-heading">Main</p>
            <div className="app-nav-list">{renderLinks(visibleMainLinks)}</div>
          </nav>

          <nav className="app-nav-section" aria-label="Personal navigation">
            <p className="app-nav-heading">Personal</p>
            <div className="app-nav-list">{renderLinks(personalLinks)}</div>
          </nav>
        </div>
        <div className="app-sidebar-footer">{renderAuthAction()}</div>
      </aside>

      <div className="app-content">
        <header className="app-header">
          <div className="app-header-inner">
            <div className="app-header-start">
              <button
                type="button"
                className="app-icon-button app-mobile-menu-button"
                onClick={() => setMobileOpen(true)}
                aria-controls="app-mobile-navigation"
                aria-expanded={mobileOpen}
                aria-label="Open navigation"
              >
                <Menu className="h-5 w-5" aria-hidden="true" />
              </button>
              <Link href="/" className="app-header-brand lg:hidden" aria-label="Blanket Run home">
                <span className="app-brand-mark" aria-hidden="true">
                  <HeartHandshake className="h-5 w-5" />
                </span>
              </Link>
              <div>
                <p className="app-header-greeting">
                  {firstName ? `${timeGreeting}, ${firstName}` : timeGreeting}
                </p>
                <p className="app-header-title">{pageTitle}</p>
              </div>
            </div>

            <div className="app-header-actions">
              {onSearch && (
                <form
                  role="search"
                  className="app-header-search"
                  onSubmit={(event) => {
                    event.preventDefault();
                    onSearch(searchQuery.trim());
                  }}
                >
                  <input
                    type="search"
                    value={searchQuery}
                    onChange={(event) => setSearchQuery(event.target.value)}
                    placeholder="Search missions"
                    aria-label="Search missions"
                  />
                  <button type="submit" aria-label="Search">
                    <Search className="h-4 w-4" aria-hidden="true" />
                  </button>
                </form>
              )}
              <Link
                href="/mid-route"
                className="app-icon-button"
                title="Notifications"
                aria-label="Notifications"
              >
                <Bell className="h-4 w-4" aria-hidden="true" />
              </Link>
              <Link
                href={hasToken ? "/dashboard" : "/login"}
                className="app-header-avatar"
                aria-label={hasToken ? "Open your dashboard" : "Sign in"}
                title={hasToken ? "Your dashboard" : "Sign in"}
              >
                {initials || <User className="h-4 w-4" aria-hidden="true" />}
              </Link>
            </div>
          </div>
        </header>

        {dispatchNotice && (
          <div className="dispatch-toast" role="alert">
            <Bell className="dispatch-toast-icon mt-0.5 h-5 w-5" aria-hidden="true" />
            <div className="dispatch-toast-copy">
              <strong className="text-sm">{dispatchNotice.title}</strong>
              <p>{dispatchNotice.message}</p>
              <Link
                href={
                  dispatchNotice.runId
                    ? `/mid-route?run=${encodeURIComponent(dispatchNotice.runId)}`
                    : "/mid-route"
                }
                onClick={() => setDispatchNotice(null)}
                className="dispatch-toast-link"
              >
                Review destination <ArrowRight className="h-4 w-4" aria-hidden="true" />
              </Link>
            </div>
            <button
              type="button"
              onClick={() => setDispatchNotice(null)}
              className="dispatch-toast-dismiss"
              aria-label="Dismiss delivery alert"
            >
              <X className="h-4 w-4" aria-hidden="true" />
            </button>
          </div>
        )}

        <main className={`app-main${wideContent ? " app-main--wide" : ""}`}>
          {children}
        </main>
      </div>

      {mobileOpen && (
        <>
          <button
            type="button"
            className="app-mobile-backdrop"
            onClick={() => setMobileOpen(false)}
            aria-label="Close navigation"
          />
          <aside
            id="app-mobile-navigation"
            className="app-mobile-drawer"
            role="dialog"
            aria-modal="true"
            aria-label="Mobile navigation"
          >
            <div className="app-mobile-drawer-header">
              <Link href="/" onClick={() => setMobileOpen(false)} aria-label="Blanket Run home">
                <Brand />
              </Link>
              <button
                type="button"
                className="app-icon-button"
                onClick={() => setMobileOpen(false)}
                aria-label="Close navigation"
              >
                <X className="h-5 w-5" aria-hidden="true" />
              </button>
            </div>
            <nav className="app-nav-section" aria-label="Main navigation">
              <p className="app-nav-heading">Main</p>
              <div className="app-nav-list">{renderLinks(visibleMainLinks)}</div>
            </nav>
            <nav className="app-nav-section" aria-label="Personal navigation">
              <p className="app-nav-heading">Personal</p>
              <div className="app-nav-list">{renderLinks(personalLinks)}</div>
            </nav>
            <div className="app-sidebar-footer">{renderAuthAction()}</div>
          </aside>
        </>
      )}
    </div>
  );
}
