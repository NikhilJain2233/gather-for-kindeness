/** Page: Achievements ( /achievements ) — badges, coins and certificates. */
import { createFileRoute } from "@tanstack/react-router";
import {
  Award,
  Coins,
  Compass,
  Gift,
  Lock,
  MessageCircleHeart,
  ScrollText,
  ShieldCheck,
  Users,
  Zap,
  type LucideIcon,
} from "lucide-react";

import { AppShell } from "@/components/blanket/AppShell";
import { Chip, Meter, PageHeader, Panel } from "@/components/blanket/ui";
import { BASE_PIECES } from "@/game/logic";
import { useGame } from "@/game/store";
import { pageHead } from "@/lib/page-head";
import { cn } from "@/lib/utils";

export const Route = createFileRoute("/achievements")({
  head: () =>
    pageHead(
      "Achievements",
      "Badges, community coins and certificates earned from completed deliveries and donations.",
    ),
  component: AchievementsPage,
});

interface Badge {
  icon: LucideIcon;
  name: string;
  rarity: "Common" | "Rare" | "Epic";
  unlocked: boolean;
  how: string;
}

function AchievementsPage() {
  const { state } = useGame();
  const total = state.pieces + BASE_PIECES;

  const badges: Badge[] = [
    {
      icon: Award,
      name: "First Wrap",
      rarity: "Common",
      unlocked: state.runs > 0,
      how: "Complete a delivery",
    },
    {
      icon: Gift,
      name: "Open-Handed",
      rarity: "Common",
      unlocked: state.donated > 0,
      how: "Register a donation",
    },
    {
      icon: Compass,
      name: "Route Ranger",
      rarity: "Rare",
      unlocked: state.reroutes > 0,
      how: "Accept a new route",
    },
    {
      icon: ShieldCheck,
      name: "Winter Guardian",
      rarity: "Epic",
      unlocked: state.runs > 0 && state.reroutes > 0,
      how: "Deliver after a reroute",
    },
    { icon: Award, name: "Winter Warrior", rarity: "Rare", unlocked: true, how: "Earned earlier" },
    { icon: Users, name: "Team Player", rarity: "Rare", unlocked: true, how: "Earned earlier" },
    { icon: Zap, name: "Speed Helper", rarity: "Rare", unlocked: true, how: "Earned earlier" },
    {
      icon: MessageCircleHeart,
      name: "Helpful Voice",
      rarity: "Common",
      unlocked: state.posts > 0,
      how: "Post in the community",
    },
  ];

  const certificates = [
    { name: "Winter Relief Rookie", goal: 50, note: "First 50 pieces milestone" },
    { name: "Winter Relief Champion", goal: 100, note: "100+ blankets and jackets milestone" },
  ];

  return (
    <AppShell>
      <PageHeader
        eyebrow="Rewards"
        title="Achievements"
        description="Badges and certificates come from completed deliveries and donations only, never from claims or speed."
      />

      <section className="flex flex-col gap-2 rounded-xl bg-ember-gradient p-5 text-ember-foreground shadow-card sm:flex-row sm:items-center sm:justify-between sm:p-6">
        <p className="flex items-center gap-3 font-display text-2xl font-semibold">
          <Coins className="size-7" /> {state.coins} community coins
        </p>
        <p className="text-sm">Spend them on certificates and team banners (coming soon)</p>
      </section>

      <h2 className="mt-8 mb-3 text-xl font-semibold">Badges</h2>
      <ul className="grid grid-cols-2 gap-4 md:grid-cols-4">
        {badges.map((badge) => (
          <li
            key={badge.name}
            className={cn(
              "rounded-xl border bg-card p-5 text-center shadow-card",
              !badge.unlocked && "bg-muted/60 shadow-none",
            )}
          >
            <span
              className={cn(
                "mx-auto grid size-16 place-items-center rounded-full",
                badge.unlocked
                  ? "bg-ember-gradient text-ember-foreground shadow-md"
                  : "bg-muted text-muted-foreground",
              )}
            >
              {badge.unlocked ? <badge.icon className="size-8" /> : <Lock className="size-6" />}
            </span>
            <p className="mt-3 font-semibold">{badge.name}</p>
            <Chip
              tone={badge.rarity === "Epic" ? "ember" : badge.rarity === "Rare" ? "info" : "mint"}
            >
              {badge.rarity}
            </Chip>
            <p className="mt-2 text-xs text-muted-foreground">
              {badge.unlocked ? "Unlocked" : badge.how}
            </p>
          </li>
        ))}
      </ul>

      <h2 className="mt-8 mb-3 text-xl font-semibold">Certificates</h2>
      <div className="grid gap-4 sm:grid-cols-2">
        {certificates.map((certificate) => {
          const earned = total >= certificate.goal;
          return (
            <Panel key={certificate.name} className={earned ? "bg-mint-gradient" : "bg-muted/60"}>
              <div className="flex items-center justify-between">
                <Chip tone={earned ? "solid" : "muted"}>
                  <ScrollText /> {earned ? "Certificate earned" : "Certificate locked"}
                </Chip>
              </div>
              <h3 className="mt-3 text-lg font-semibold">{certificate.name}</h3>
              <p className="text-sm text-muted-foreground">
                {certificate.note} · {total} so far
              </p>
              <Meter
                value={total / certificate.goal}
                label={`${certificate.name} progress`}
                className="mt-3"
              />
            </Panel>
          );
        })}
      </div>
    </AppShell>
  );
}
