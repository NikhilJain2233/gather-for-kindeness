"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import {
  Bell,
  Compass,
  Flame,
  HeartHandshake,
  Home,
  LogOut,
  MapPin,
  Menu,
  QrCode,
  Route,
  Search,
  Settings,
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
}

interface RunSnapshot {
  status: string;
  shelter_need_id: string;
  shelter_name: string;
  suggested_reroute_need_id: string | null;
}

const mainLinks = [
  { href: "/dashboard", label: "Dashboard", icon: Home },
  { href: "/dispatch", label: "Missions & Dispatch", icon: Truck, badge: "Live" },
  { href: "/explore", label: "Explore Map", icon: MapPin },
  { href: "/shelters", label: "Shelters & Triage", icon: Compass },
  { href: "/mid-route", label: "Mid-Route Reroute", icon: Route },
  { href: "/donor", label: "Donations", icon: HeartHandshake },
  { href: "/scan", label: "Scan QR", icon: QrCode },
];

const personalLinks = [
  { href: "/volunteer", label: "Nearby Pickups", icon: Flame },
  { href: "/mission-complete", label: "Achievements", icon: ShieldCheck },
];

export default function AppShell({
  children,
  theme = "dark",
  layout = "standard",
  onSearch,
}: {
  children: React.ReactNode;
  theme?: "light" | "dark";
  layout?: "standard" | "dashboard";
  onSearch?: (query: string) => void;
}) {
  const pathname = usePathname();
  const router = useRouter();
  const [hasToken, setHasToken] = useState(false);
  const [userName, setUserName] = useState("");
  const [userHandle, setUserHandle] = useState("");
  const [userCity, setUserCity] = useState("");
  const [userRole, setUserRole] = useState("");
  const [profileLoaded, setProfileLoaded] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);
  const [searchQuery, setSearchQuery] = useState("");
  const [dispatchNotice, setDispatchNotice] = useState<DispatchNotice | null>(null);
  const previousRunsRef = useRef<Map<string, RunSnapshot> | null>(null);
  const pollingErrorRef = useRef(false);

  useEffect(() => {
    let cancelled = false;
    const token = localStorage.getItem("blanket-run-token");
    Promise.resolve().then(() => {
      if (cancelled) return;
      setHasToken(Boolean(token));
      if (!token) return;
      apiFetch("/v1/users/me")
        .then((res) => (res.ok ? res.json() : null))
        .then((body) => {
          if (cancelled) return;
          const profile = body?.data as UserProfile | undefined;
          if (profile?.full_name) {
            setUserName(profile.full_name);
          } else if (profile?.email) {
            setUserName(profile.email.split("@")[0]);
          }
          setUserHandle(profile?.email?.split("@")[0] ?? "");
          setUserCity(profile?.city ?? "");
          setUserRole(profile?.platform_roles?.[0]?.replaceAll("_", " ").toLowerCase() ?? "");
        })
        .catch(() => {})
        .finally(() => {
          if (!cancelled) setProfileLoaded(true);
        });
    });
    return () => {
      cancelled = true;
    };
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

        const previousRuns = previousRunsRef.current;
        if (previousRuns) {
          const notices: DispatchNotice[] = [];
          for (const run of runs) {
            const previous = previousRuns.get(run.run_id);
            if (!previous) {
              if (run.rerouted_from_need_id) {
                notices.push({
                  kind: "route",
                  title: "Delivery route updated",
                  message: `A new delivery route was assigned to ${run.shelter_name}.`,
                });
              }
              continue;
            }

            if (previous.shelter_need_id !== run.shelter_need_id) {
              notices.push({
                kind: "route",
                title: "Delivery destination changed",
                message: `Run #${run.run_id.slice(0, 8)} is now headed to ${run.shelter_name}.`,
              });
            } else if (
              run.status === "REROUTE_NEEDED" &&
              previous.status !== "REROUTE_NEEDED"
            ) {
              notices.push({
                kind: "route",
                title: "Mid-route change needs attention",
                message: `A shelter need changed for run #${run.run_id.slice(0, 8)}. Review its suggested destination.`,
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

  function signOut() {
    localStorage.removeItem("blanket-run-token");
    setHasToken(false);
    setDispatchNotice(null);
    setUserName("");
    setUserHandle("");
    setUserCity("");
    setUserRole("");
    router.push("/login");
  }

  const firstName = userName.split(" ")[0];
  const greeting = firstName
    ? `Good evening, ${firstName}!`
    : hasToken
      ? "Welcome back"
      : "Welcome";
  const initials = userName
    .split(" ")
    .map((p) => p[0])
    .join("")
    .slice(0, 2)
    .toUpperCase();
  const profileSubtitle = !hasToken
    ? "Sign in to view your profile"
    : profileLoaded
      ? userCity || userRole || "Profile details unavailable"
      : "Loading profile…";

  return (
    <div
      data-theme={theme}
      className={`app-shell flex min-h-screen bg-[#f5f8f6] text-[#172b4d] ${theme === "dark" ? "app-shell-dark" : ""} ${layout === "dashboard" ? "dashboard-shell" : ""}`}
    >
      {dispatchNotice && (
        <div
          className="fixed left-1/2 top-4 z-[80] w-[calc(100%-2rem)] max-w-lg -translate-x-1/2 rounded-2xl border border-[#d5e0da] bg-white p-4 text-[#172b4d] shadow-xl"
          role="alert"
        >
          <div className="flex items-start gap-3">
            <Bell className="mt-0.5 h-5 w-5 shrink-0 text-[#0b6e4f]" aria-hidden="true" />
            <div className="min-w-0 flex-1">
              <p className="text-sm font-extrabold">{dispatchNotice.title}</p>
              <p className="mt-1 text-xs leading-relaxed text-slate-600">
                {dispatchNotice.message}
              </p>
              <Link
                href="/mid-route"
                onClick={() => setDispatchNotice(null)}
                className="mt-3 inline-flex items-center gap-1 text-xs font-bold text-[#0b6e4f]"
              >
                Review delivery <Route className="h-3.5 w-3.5" aria-hidden="true" />
              </Link>
            </div>
            <button
              type="button"
              onClick={() => setDispatchNotice(null)}
              className="rounded-lg p-1 text-slate-500 hover:bg-slate-100"
              aria-label="Dismiss delivery alert"
            >
              <X className="h-4 w-4" aria-hidden="true" />
            </button>
          </div>
        </div>
      )}
      {/* Desktop Sidebar */}
      <aside
        className={
          layout === "dashboard"
            ? "dashboard-rail sticky top-0 hidden h-screen w-[72px] shrink-0 flex-col justify-between p-3 lg:flex"
            : "hidden w-64 shrink-0 flex-col justify-between border-r border-[#e1eae4] bg-white p-4 lg:flex"
        }
      >
        <div>
          <Link
            href="/dashboard"
            aria-label="Blanket Run dashboard"
            className={layout === "dashboard" ? "dashboard-rail-logo" : "flex items-center gap-3 px-2 py-1"}
          >
            <div className="grid h-10 w-10 place-items-center rounded-xl bg-[#0b6e4f] text-white font-extrabold shadow-sm">
              BR
            </div>
            {layout !== "dashboard" && (
              <div>
                <p className="text-sm font-extrabold leading-tight text-[#172b4d]">Blanket Run</p>
                <p className="text-[11px] font-semibold text-slate-500">Social Impact RPG</p>
              </div>
            )}
          </Link>

          {/* Mini Profile Card */}
          {layout !== "dashboard" && (
            <div className="mt-5 rounded-2xl border border-[#e1eae4] bg-[#f8fbf9] p-3">
              <div className="flex items-center gap-2.5">
                <div className="grid h-9 w-9 place-items-center rounded-full bg-[#dff3ea] text-xs font-extrabold text-[#0b6e4f]">
                  {initials || <User className="h-4 w-4" aria-hidden="true" />}
                </div>
                <div className="min-w-0">
                  <p className="truncate text-xs font-extrabold text-[#172b4d]">{userName || (hasToken ? "Your profile" : "Guest")}</p>
                  <p className="truncate text-[11px] font-semibold text-slate-500">{profileSubtitle}</p>
                </div>
              </div>
            </div>
          )}
          {layout !== "dashboard" && (
            <p className="mt-6 px-2 text-[10px] font-extrabold uppercase tracking-wider text-slate-400">
              Main
            </p>
          )}
          <nav
            aria-label="Main navigation"
            className={layout === "dashboard" ? "dashboard-rail-nav mt-7" : "mt-1.5 space-y-1"}
          >
            {mainLinks.map(({ href, label, icon: Icon, badge }) => {
              const active = pathname === href || pathname.startsWith(`${href}/`);
              return (
                <Link
                  key={href}
                  href={href}
                  title={layout === "dashboard" ? label : undefined}
                  aria-label={layout === "dashboard" ? label : undefined}
                  aria-current={active ? "page" : undefined}
                  className={
                    layout === "dashboard"
                      ? `dashboard-rail-link ${active ? "is-active" : ""}`
                      : `app-nav-link flex items-center justify-between rounded-xl px-3 py-2 text-sm font-semibold transition ${
                          active
                            ? "app-nav-active bg-[#dff3ea] text-[#0b6e4f]"
                            : "text-slate-600 hover:bg-slate-50 hover:text-[#172b4d]"
                        }`
                  }
                >
                  <span className={layout === "dashboard" ? "contents" : "flex items-center gap-2.5"}>
                    <Icon className="h-4 w-4" />
                    {layout === "dashboard" ? <span className="sr-only">{label}</span> : label}
                  </span>
                  {badge && layout !== "dashboard" && (
                    <span className="rounded-full bg-[#0b6e4f] px-2 py-0.5 text-[10px] font-bold text-white">
                      {badge}
                    </span>
                  )}
                </Link>
              );
            })}
          </nav>

          {layout !== "dashboard" && (
            <p className="mt-6 px-2 text-[10px] font-extrabold uppercase tracking-wider text-slate-400">
              Personal
            </p>
          )}
          <nav
            aria-label="Personal navigation"
            className={layout === "dashboard" ? "dashboard-rail-nav mt-3" : "mt-1.5 space-y-1"}
          >
            {personalLinks.map(({ href, label, icon: Icon }) => {
              const active = pathname === href || pathname.startsWith(`${href}/`);
              return (
                <Link
                  key={href}
                  href={href}
                  title={layout === "dashboard" ? label : undefined}
                  aria-label={layout === "dashboard" ? label : undefined}
                  aria-current={active ? "page" : undefined}
                  className={
                    layout === "dashboard"
                      ? `dashboard-rail-link ${active ? "is-active" : ""}`
                      : `app-nav-link flex items-center gap-2.5 rounded-xl px-3 py-2 text-sm font-semibold transition ${
                          active
                            ? "app-nav-active bg-[#dff3ea] text-[#0b6e4f]"
                            : "text-slate-600 hover:bg-slate-50 hover:text-[#172b4d]"
                        }`
                  }
                >
                  <Icon className="h-4 w-4" />
                  {layout === "dashboard" ? <span className="sr-only">{label}</span> : label}
                </Link>
              );
            })}
          </nav>
        </div>

        {layout === "dashboard" ? (
          <div className="dashboard-rail-footer">
            <button
              type="button"
              disabled
              title="Settings are not available yet"
              aria-label="Settings are not available yet"
              className="dashboard-rail-link cursor-not-allowed opacity-50"
            >
              <Settings className="h-4 w-4" />
            </button>
            {hasToken ? (
              <button
                type="button"
                onClick={signOut}
                title="Sign out"
                aria-label="Sign out"
                className="dashboard-rail-link"
              >
                <LogOut className="h-4 w-4" />
              </button>
            ) : (
              <Link href="/login" title="Sign in" aria-label="Sign in" className="dashboard-rail-link">
                <User className="h-4 w-4" />
              </Link>
            )}
          </div>
        ) : (
          <div className="border-t border-[#e1eae4] pt-3">
            {hasToken ? (
              <button
                type="button"
                onClick={signOut}
                className="flex w-full items-center gap-2.5 rounded-xl px-3 py-2 text-sm font-semibold text-slate-600 hover:bg-slate-50"
              >
                <LogOut className="h-4 w-4" />
                Sign out
              </button>
            ) : (
              <Link
                href="/login"
                className="flex w-full items-center justify-center gap-2 rounded-xl bg-[#0b6e4f] px-3 py-2.5 text-sm font-bold text-white"
              >
                <User className="h-4 w-4" />
                Sign in
              </Link>
            )}
          </div>
        )}
      </aside>

      {/* Main Content Area */}
      <div className="flex min-w-0 flex-1 flex-col">
        <header
          className={
            layout === "dashboard"
              ? "dashboard-topbar sticky top-0 z-20"
              : "sticky top-0 z-20 border-b border-[#e1eae4] bg-white/95 backdrop-blur"
          }
        >
          {layout === "dashboard" ? (
            <div className="dashboard-topbar-inner">
              <div className="min-w-0">
                <p className="dashboard-welcome">Welcome back{firstName ? `, ${firstName}` : ""}</p>
                <p className="dashboard-wordmark">Blanket Run</p>
              </div>
              <div className="dashboard-topbar-actions">
                <form
                  role="search"
                  className="dashboard-search"
                  onSubmit={(event) => {
                    event.preventDefault();
                    onSearch?.(searchQuery.trim());
                  }}
                >
                  <input
                    type="search"
                    value={searchQuery}
                    onChange={(event) => setSearchQuery(event.target.value)}
                    placeholder="Search missions..."
                    aria-label="Search missions"
                  />
                  <button type="submit" className="dashboard-search-button" aria-label="Search">
                    <Search className="h-4 w-4" />
                  </button>
                </form>
                <Link
                  href="/mid-route"
                  className="dashboard-topbar-icon"
                  title="Notifications"
                  aria-label="Notifications"
                >
                  <Bell className="h-4 w-4" />
                </Link>
                <div className="dashboard-user">
                  <div className="dashboard-user-avatar" aria-hidden="true">
                    {initials || <User className="h-4 w-4" />}
                  </div>
                  <div className="hidden min-w-0 md:block">
                    <p className="truncate text-xs font-bold">{userName || (hasToken ? "Neighbor" : "Guest")}</p>
                    <p className="dashboard-user-handle truncate">@{userHandle || "neighbor"}</p>
                  </div>
                </div>
              </div>
            </div>
          ) : (
          <div className="mx-auto flex max-w-7xl items-center justify-between gap-3 px-4 py-3 sm:px-6">
            <div className="flex items-center gap-3">
              <button
                type="button"
                onClick={() => setMobileOpen((v) => !v)}
                className="rounded-lg border border-slate-200 p-2 text-slate-600 lg:hidden"
                aria-label="Toggle navigation"
              >
                {mobileOpen ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
              </button>
              <div>
                <p className="text-base font-extrabold text-[#172b4d] sm:text-lg">
                  {greeting}
                </p>
                <p className="hidden text-xs text-slate-500 sm:block">
                  {userName ? "Ready to coordinate winter relief today?" : "Explore current ways to help in your area."}
                </p>
              </div>
            </div>

            <div className="flex items-center gap-2.5">
              <div className="hidden items-center gap-2 rounded-xl border border-slate-200 bg-[#f8fbf9] px-3 py-1.5 md:flex">
                <Search className="h-4 w-4 text-slate-400" />
                <input
                  type="text"
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  placeholder="Search missions, shelters..."
                  className="w-48 bg-transparent text-xs outline-none"
                />
              </div>
              <Link
                href="/mid-route"
                className="relative rounded-xl border border-slate-200 bg-white p-2 text-slate-600 hover:bg-slate-50"
                title="Mid-Route Alerts"
              >
                <Bell className="h-4 w-4" />
              </Link>
              <div className="grid h-9 w-9 place-items-center rounded-full border-2 border-[#0b6e4f] bg-[#dff3ea] text-xs font-extrabold text-[#0b6e4f]">
                {initials || <User className="h-4 w-4" aria-hidden="true" />}
              </div>
            </div>
          </div>
          )}

          {layout !== "dashboard" && mobileOpen && (
            <nav className="border-t border-[#e1eae4] bg-white px-4 py-3 lg:hidden">
              <div className="grid grid-cols-2 gap-2">
                {mainLinks.map(({ href, label }) => (
                  <Link
                    key={href}
                    href={href}
                    onClick={() => setMobileOpen(false)}
                    className={`rounded-xl px-3 py-2 text-xs font-bold ${
                      pathname === href
                        ? "bg-[#dff3ea] text-[#0b6e4f]"
                        : "bg-slate-50 text-slate-700"
                    }`}
                  >
                    {label}
                  </Link>
                ))}
              </div>
            </nav>
          )}
        </header>

        <main
          className={
            layout === "dashboard"
              ? "dashboard-main mx-auto w-full max-w-7xl flex-1 px-4 py-6 pb-24 sm:px-6 lg:pb-8"
              : "mx-auto w-full max-w-7xl flex-1 px-4 py-6 sm:px-6"
          }
        >
          {children}
        </main>
        {layout === "dashboard" && (
          <nav className="dashboard-mobile-nav lg:hidden" aria-label="Mobile navigation">
            {[...mainLinks, ...personalLinks].map(({ href, label, icon: Icon }) => {
              const active = pathname === href || pathname.startsWith(`${href}/`);
              return (
                <Link
                  key={href}
                  href={href}
                  aria-label={label}
                  aria-current={active ? "page" : undefined}
                  className={`dashboard-mobile-link ${active ? "is-active" : ""}`}
                >
                  <Icon className="h-4 w-4" aria-hidden="true" />
                  <span>{label}</span>
                </Link>
              );
            })}
          </nav>
        )}
      </div>
    </div>
  );
}
