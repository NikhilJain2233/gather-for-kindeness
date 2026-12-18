/** Page: Dashboard ( /dashboard ) */
import { createFileRoute, Link } from "@tanstack/react-router";
import {
  CalendarDays,
  Compass,
  Flame,
  Globe,
  HeartHandshake,
  Package,
  Play,
  Truck,
  Zap,
  Award,
  Users,
} from "lucide-react";

import { AppShell } from "@/components/blanket/AppShell";
import { LevelChip, XpTag } from "@/components/blanket/mission-bits";
import {
  Avatar,
  Chip,
  Meter,
  PageHeader,
  Panel,
  SectionTitle,
  StatTile,
} from "@/components/blanket/ui";
import { Button } from "@/components/ui/button";
import {
  BASE_DELIVERIES,
  describeItems,
  leaderboard,
  levelIndex,
  levelName,
  nextLevelName,
  nextThreshold,
} from "@/game/logic";
import { ME } from "@/game/seed";
import { useGame } from "@/game/store";
import { pageHead } from "@/lib/page-head";

export const Route = createFileRoute("/dashboard")({
  head: () =>
    pageHead(
      "Dashboard",
      "Your level, daily quests, recommended pickup missions and community impact at a glance.",
    ),
  component: DashboardPage,
});

const ACTIVITY = [
  { who: "Sarah", avatar: "👩", what: "completed Winter Warmth Drive.", when: "12m ago" },
  { who: "Rahul", avatar: "🧑", what: "earned the Community Hero badge.", when: "38m ago" },
  { who: "Team Gwalior", avatar: "👥", what: "reached 80% of its weekly goal.", when: "1h ago" },
];

const BADGE_PREVIEW = [
  { icon: Award, label: "Winter Warrior" },
  { icon: Users, label: "Team Player" },
  { icon: Zap, label: "Speed Helper" },
];

function DashboardPage() {
  const { state, actions } = useGame();
  const level = levelIndex(state.xp) + 1;
  const goal = nextThreshold(state.xp);
  const available = state.donations.filter((d) => d.status === "AVAILABLE");
  const campaign = Math.min(50, 32 + state.pieces);
  const board = leaderboard(state);
  const rank = board.findIndex((p) => p.isMe) + 1;
  const deliveries = BASE_DELIVERIES + state.runs;

  const quests = [
    { label: "Complete one pickup", done: state.runs > 0, xp: 20, icon: Package },
    { label: "Help another volunteer", done: state.posts > 0, xp: 15, icon: HeartHandshake },
    { label: "Explore a new area", done: state.explored > 0, xp: 10, icon: Compass },
  ];

  return (
    <AppShell>
      <PageHeader
        eyebrow={ME.locality}
        title={`Welcome back, ${ME.name.split(" ")[0] ?? ""}!`}
        description="Ready to make an impact today?"
      />

      <div className="grid gap-6 xl:grid-cols-[minmax(0,1.5fr)_minmax(0,1fr)]">
        {/* Main column */}
        <div className="min-w-0 space-y-6">
          <Panel>
            <div className="flex flex-col gap-4 sm:flex-row sm:items-center">
              <Avatar name={ME.name} size="lg" />
              <div className="min-w-0 flex-1">
                <div className="mb-1.5 flex flex-wrap gap-1.5">
                  <Chip>
                    Level {level} • {levelName(state.xp)}
                  </Chip>
                  <Chip tone="ember">
                    <Flame /> {ME.streakDays}-day streak
                  </Chip>
                </div>
                <h2 className="truncate text-2xl font-extrabold">{ME.name}</h2>
                <p className="text-sm text-muted-foreground">
                  {Math.max(0, goal - state.xp)} XP to unlock {nextLevelName(state.xp)}
                </p>
              </div>
              <p className="font-display text-xl font-extrabold whitespace-nowrap">
                {state.xp} / {goal} XP
              </p>
            </div>
            <Meter value={state.xp / goal} label="Level progress" className="mt-4 h-3" />
          </Panel>

          <div className="grid gap-6 md:grid-cols-2 xl:grid-cols-1 2xl:grid-cols-[minmax(0,1.25fr)_minmax(0,1fr)]">
            {/* Featured mission */}
            <section className="relative overflow-hidden rounded-2xl bg-brand-gradient p-6 text-primary-foreground shadow-lift">
              <Truck
                aria-hidden="true"
                className="absolute -right-6 -bottom-8 size-44 text-white/10"
                strokeWidth={1.2}
              />
              <span className="inline-flex rounded-full bg-ember px-2.5 py-0.5 text-xs font-bold text-ember-foreground">
                Featured • Medium
              </span>
              <h3 className="mt-3 text-2xl font-extrabold tracking-wide">WINTER WARMTH DRIVE</h3>
              <p className="mt-1 text-primary-foreground/85">
                Help distribute 50 blankets to families this winter.
              </p>
              <div className="mt-6 flex items-center justify-between text-sm">
                <span className="text-primary-foreground/80">Route progress</span>
                <b>{campaign} / 50 blankets</b>
              </div>
              <Meter
                value={campaign / 50}
                label="Winter Warmth Drive progress"
                tone="ember"
                className="mt-2 bg-white/20"
              />
              <Button
                asChild
                className="relative mt-5 h-11 w-full rounded-xl bg-card font-bold text-primary hover:bg-card/90"
              >
                <Link to={state.run ? "/mission" : "/map"}>
                  <Play /> Continue mission
                </Link>
              </Button>
            </section>

            {/* Daily quests */}
            <Panel>
              <SectionTitle title="Daily quests" aside="Resets in 6h" />
              <ul className="mt-4 space-y-2">
                {quests.map((quest) => (
                  <li
                    key={quest.label}
                    className={`flex items-center gap-3 rounded-xl p-3 ${quest.done ? "bg-secondary" : "bg-muted"}`}
                  >
                    <quest.icon className="size-5 shrink-0 text-primary" />
                    <span className="min-w-0 flex-1 text-sm font-semibold">
                      {quest.label}
                      <span className="block text-xs font-normal text-muted-foreground">
                        {quest.done ? "1/1 done" : "0/1 to complete"}
                      </span>
                    </span>
                    <XpTag xp={quest.xp} />
                  </li>
                ))}
              </ul>
              <p className="mt-3 text-xs text-muted-foreground">
                Weekly challenge: {14 + state.runs}/20 blankets · +100 XP
              </p>
            </Panel>
          </div>

          {/* Recommended missions */}
          <div>
            <SectionTitle
              title="Recommended missions"
              aside={
                <Link to="/map" className="font-bold text-primary hover:underline">
                  View all
                </Link>
              }
            />
            {available.length === 0 ? (
              <p className="mt-3 text-muted-foreground">No missions open. Check back soon.</p>
            ) : (
              <div className="mt-3 grid gap-4 sm:grid-cols-3">
                {available.slice(0, 3).map((mission) => (
                  <article
                    key={mission.id}
                    className="flex flex-col rounded-2xl border bg-card p-4 shadow-card"
                  >
                    <div className="flex items-center justify-between">
                      <LevelChip level={mission.level} />
                      <XpTag xp={mission.xp} />
                    </div>
                    <h4 className="mt-3 font-bold">{mission.title}</h4>
                    <p className="mt-0.5 text-sm text-muted-foreground">
                      {mission.km} km · {describeItems(mission)}
                    </p>
                    <Button
                      asChild
                      variant="outline"
                      className="mt-4 h-10 w-full rounded-xl font-semibold"
                    >
                      <Link
                        to="/map"
                        search={{ spot: `pickup-${mission.id}` }}
                        onClick={() => actions.markExplored()}
                      >
                        View mission
                      </Link>
                    </Button>
                  </article>
                ))}
              </div>
            )}
          </div>
        </div>

        {/* Side column */}
        <div className="min-w-0 space-y-6">
          <Panel>
            <SectionTitle title="Community impact" aside={<Globe className="size-5" />} />
            <div className="mt-4 grid grid-cols-2 gap-3">
              <StatTile
                value={(1480 + state.pieces).toLocaleString("en-IN")}
                label="blankets distributed"
              />
              <StatTile value="340" label="families helped" />
              <StatTile value="128" label="active volunteers" />
              <StatTile value={412 + state.runs} label="completed missions" />
            </div>
          </Panel>

          <Panel>
            <SectionTitle
              title="Achievements"
              aside={
                <Link to="/achievements" className="font-bold text-primary hover:underline">
                  View all
                </Link>
              }
            />
            <div className="mt-4 grid grid-cols-3 gap-2">
              {BADGE_PREVIEW.map((badge) => (
                <div key={badge.label} className="rounded-xl border px-2 py-3 text-center">
                  <span className="mx-auto grid size-10 place-items-center rounded-full bg-ember-gradient text-ember-foreground">
                    <badge.icon className="size-5" />
                  </span>
                  <p className="mt-2 text-xs font-semibold">{badge.label}</p>
                </div>
              ))}
            </div>
            <p className="mt-4 text-xs text-muted-foreground">
              Next: 50 Deliveries Club {deliveries}/50
            </p>
            <Meter value={deliveries / 50} label="50 Deliveries Club progress" className="mt-2" />
          </Panel>

          <Panel>
            <SectionTitle title="Weekly leaderboard" aside={`You: #${rank}`} />
            <ol className="mt-3 divide-y">
              {board.slice(0, 3).map((player, index) => (
                <li key={player.name} className="flex items-center gap-3 py-2.5 text-sm">
                  <b className="w-4 text-muted-foreground">{index + 1}</b>
                  <Avatar name={player.name} size="sm" />
                  <span className="min-w-0 flex-1 truncate font-semibold">{player.name}</span>
                  <b className="whitespace-nowrap">{player.weekXp.toLocaleString("en-IN")} XP</b>
                </li>
              ))}
            </ol>
          </Panel>

          <Panel>
            <SectionTitle title="Community activity" />
            <ul className="mt-3 space-y-3">
              {ACTIVITY.map((item) => (
                <li key={item.who} className="flex items-center gap-3 text-sm">
                  <Avatar name={item.who} size="sm" />
                  <span className="min-w-0">
                    <b>{item.who}</b> {item.what}
                    <span className="block text-xs text-muted-foreground">{item.when}</span>
                  </span>
                </li>
              ))}
              {state.runs > 0 ? (
                <li className="flex items-center gap-3 text-sm">
                  <Avatar name={ME.name} size="sm" />
                  <span>
                    <b>You</b> completed a delivery.
                    <span className="block text-xs text-muted-foreground">just now</span>
                  </span>
                </li>
              ) : null}
            </ul>
          </Panel>

          <Panel>
            <SectionTitle title="Upcoming events" aside={<CalendarDays className="size-5" />} />
            <p className="mt-3 font-bold">Campus Blanket Drive</p>
            <p className="text-sm text-muted-foreground">Saturday, 10:00 AM</p>
            <div className="mt-4 flex items-center justify-between text-sm">
              <span className="text-muted-foreground">Community challenge</span>
              <b>{410 + state.pieces}/500</b>
            </div>
            <Meter
              value={(410 + state.pieces) / 500}
              label="Community challenge progress"
              className="mt-2"
            />
          </Panel>
        </div>
      </div>
    </AppShell>
  );
}
