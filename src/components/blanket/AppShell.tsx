/**
 * The frame around every signed-in page: sidebar on large screens,
 * a top bar with scrolling tabs on phones. Wrap a page's content in <AppShell>.
 */
import { Link } from "@tanstack/react-router";
import {
  Award,
  Building2,
  Coins,
  Gift,
  House,
  LogOut,
  Map,
  MessagesSquare,
  Trophy,
  Truck,
} from "lucide-react";
import type { ReactNode } from "react";

import { levelIndex, levelName, nextThreshold } from "@/game/logic";
import { ME } from "@/game/seed";
import { useGame } from "@/game/store";

import { Logo } from "./Logo";
import { Avatar, Meter } from "./ui";

const NAV = [
  { to: "/dashboard", label: "Dashboard", icon: House },
  { to: "/map", label: "Explore Map", icon: Map },
  { to: "/community", label: "Community", icon: MessagesSquare },
  { to: "/leaderboard", label: "Leaderboard", icon: Trophy },
  { to: "/achievements", label: "Achievements", icon: Award },
  { to: "/donate", label: "Donate", icon: Gift },
  { to: "/shelters", label: "Shelters", icon: Building2 },
] as const;

const sideLink =
  "flex items-center gap-3 rounded-xl px-3 py-2.5 text-sm font-semibold text-sidebar-foreground/75 transition-colors hover:bg-sidebar-accent hover:text-sidebar-accent-foreground focus-visible:outline-hidden focus-visible:ring-3 focus-visible:ring-sidebar-ring [&_svg]:size-[18px]";
const sideLinkActive =
  "bg-sidebar-accent text-sidebar-accent-foreground [&_svg]:text-sidebar-primary";

const tabLink =
  "flex shrink-0 items-center gap-1.5 rounded-full px-3 py-1.5 text-sm font-semibold whitespace-nowrap text-muted-foreground transition-colors hover:bg-accent [&_svg]:size-4";
const tabLinkActive = "bg-primary text-primary-foreground hover:bg-primary";

export function AppShell({ children }: { children: ReactNode }) {
  const { state } = useGame();
  const level = levelIndex(state.xp) + 1;
  const goal = nextThreshold(state.xp);
  const hasMission = state.run !== null;

  return (
    <div className="min-h-screen bg-background lg:grid lg:grid-cols-[272px_minmax(0,1fr)]">
      {/* Sidebar (large screens) */}
      <aside className="sticky top-0 hidden h-screen flex-col gap-5 overflow-y-auto bg-sidebar p-5 text-sidebar-foreground lg:flex">
        <Link to="/dashboard" className="rounded-lg text-sidebar-accent-foreground">
          <Logo />
        </Link>

        <div className="rounded-2xl border border-sidebar-border bg-sidebar-accent/60 p-4">
          <div className="flex items-center gap-3">
            <Avatar name={ME.name} className="bg-sidebar-accent" />
            <div className="min-w-0">
              <p className="truncate font-bold text-sidebar-accent-foreground">{ME.name}</p>
              <p className="truncate text-xs text-sidebar-foreground/70">
                Lv.{level} • {levelName(state.xp)}
              </p>
            </div>
          </div>
          <Meter
            value={state.xp / goal}
            label="Progress to next level"
            tone="ember"
            className="mt-3 h-2 bg-sidebar-border"
          />
          <div className="mt-2 flex items-center justify-between text-xs text-sidebar-foreground/70">
            <span>
              {state.xp}/{goal} XP
            </span>
            <span className="inline-flex items-center gap-1 font-semibold text-sidebar-primary">
              <Coins className="size-3.5" /> {state.coins}
            </span>
          </div>
        </div>

        <nav aria-label="Main" className="flex flex-col gap-1">
          {NAV.map((item) => (
            <Link
              key={item.to}
              to={item.to}
              className={sideLink}
              activeProps={{ className: sideLinkActive }}
            >
              <item.icon /> {item.label}
            </Link>
          ))}
          {hasMission ? (
            <Link
              to="/mission"
              className={`${sideLink} mt-2 border border-sidebar-primary/40 text-sidebar-primary`}
              activeProps={{ className: sideLinkActive }}
            >
              <Truck /> Active mission
            </Link>
          ) : null}
        </nav>

        <Link to="/" className={`${sideLink} mt-auto`}>
          <LogOut /> Log out
        </Link>
      </aside>

      <div className="min-w-0">
        {/* Top bar (phones and tablets) */}
        <header className="sticky top-0 z-20 border-b bg-background/90 backdrop-blur-md lg:hidden">
          <div className="flex items-center justify-between gap-3 px-4 pt-3">
            <Link to="/dashboard">
              <Logo />
            </Link>
            <span className="rounded-full bg-secondary px-3 py-1 text-xs font-bold text-secondary-foreground">
              Lv.{level} · {state.xp} XP
            </span>
          </div>
          <nav aria-label="Main" className="flex gap-1 overflow-x-auto px-3 py-2.5">
            {hasMission ? (
              <Link to="/mission" className={tabLink} activeProps={{ className: tabLinkActive }}>
                <Truck /> Active mission
              </Link>
            ) : null}
            {NAV.map((item) => (
              <Link
                key={item.to}
                to={item.to}
                className={tabLink}
                activeProps={{ className: tabLinkActive }}
              >
                <item.icon /> {item.label}
              </Link>
            ))}
            <Link to="/" className={tabLink}>
              <LogOut /> Log out
            </Link>
          </nav>
        </header>

        <main className="mx-auto w-full max-w-6xl px-4 py-6 sm:px-6 sm:py-8 lg:px-10 lg:py-10">
          {children}
        </main>
      </div>
    </div>
  );
}
