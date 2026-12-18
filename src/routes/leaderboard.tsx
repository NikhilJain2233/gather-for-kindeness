/** Page: Leaderboard ( /leaderboard ) */
import { createFileRoute, Link } from "@tanstack/react-router";
import { Crown } from "lucide-react";

import { AppShell } from "@/components/blanket/AppShell";
import { Avatar, Chip, PageHeader, Panel } from "@/components/blanket/ui";
import { Button } from "@/components/ui/button";
import { leaderboard } from "@/game/logic";
import { useGame } from "@/game/store";
import type { Player } from "@/game/types";
import { pageHead } from "@/lib/page-head";
import { cn } from "@/lib/utils";

export const Route = createFileRoute("/leaderboard")({
  head: () =>
    pageHead(
      "Leaderboard",
      "This week's community champions, ranked by XP earned from completed deliveries.",
    ),
  component: LeaderboardPage,
});

const xp = (value: number) => `${value.toLocaleString("en-IN")} XP`;

function PodiumCard({ player, place }: { player: Player; place: 1 | 2 | 3 }) {
  const winner = place === 1;
  return (
    <div
      className={cn(
        "rounded-xl border bg-card p-5 text-center shadow-card",
        winner && "border-ember bg-mint-gradient pb-9 shadow-lift sm:-mt-6",
        place === 2 && "sm:order-first",
      )}
    >
      <Chip tone={winner ? "ember" : "muted"}>
        {winner ? <Crown /> : null}
        {["1st champion", "2nd place", "3rd place"][place - 1]}
      </Chip>
      <div className="mt-4">
        <Avatar name={player.name} size={winner ? "xl" : "lg"} />
      </div>
      <p className="mt-3 truncate font-semibold">{player.name}</p>
      <p className="font-display text-2xl font-semibold">{xp(player.weekXp)}</p>
      <p className="text-sm text-muted-foreground">{player.deliveries} deliveries</p>
    </div>
  );
}

function LeaderboardPage() {
  const { state } = useGame();
  const board = leaderboard(state);
  const myRank = board.findIndex((p) => p.isMe) + 1;
  const me = board[myRank - 1];
  const tenth = board[9];
  const [first, second, third] = board;

  return (
    <AppShell>
      <PageHeader
        eyebrow="This week"
        title="Community champions"
        description="Celebrate the people making a difference."
      />

      {first && second && third ? (
        <div className="grid gap-4 sm:grid-cols-3 sm:items-end sm:pt-6">
          <PodiumCard player={first} place={1} />
          <PodiumCard player={second} place={2} />
          <PodiumCard player={third} place={3} />
        </div>
      ) : null}

      <section className="mt-6 flex flex-col gap-4 rounded-xl bg-brand-gradient p-5 text-primary-foreground shadow-lift sm:flex-row sm:items-center sm:justify-between sm:p-6">
        <div className="flex items-center gap-4">
          <span className="font-display text-4xl font-semibold">#{myRank}</span>
          <div>
            <p className="font-semibold">You’re currently #{myRank}.</p>
            <p className="text-sm text-primary-foreground/85">
              {myRank > 10 && me && tenth
                ? `Earn ${tenth.weekXp - me.weekXp + 1} more XP to reach the top 10.`
                : "You’re in the top 10. Keep going!"}
            </p>
          </div>
        </div>
        <Button
          asChild
          className="h-11 rounded-lg bg-ember font-semibold text-ember-foreground hover:bg-ember/90"
        >
          <Link to="/map">Earn XP</Link>
        </Button>
      </section>

      <Panel className="mt-6">
        <h2 className="text-lg font-semibold">Community standings</h2>
        <ol className="mt-3">
          {board.map((player, index) => (
            <li
              key={player.name}
              className={cn(
                "grid grid-cols-[2.5rem_auto_minmax(0,1fr)_auto] items-center gap-3 border-b px-2 py-3 last:border-b-0",
                player.isMe && "rounded-lg border-b-0 bg-secondary",
              )}
            >
              <b className="text-muted-foreground">#{index + 1}</b>
              <Avatar name={player.name} size="sm" />
              <span className="min-w-0">
                <span className="block truncate font-semibold">{player.name}</span>
                <span className="block truncate text-xs text-muted-foreground">
                  Lv.{player.level} • {player.title}
                </span>
              </span>
              <span className="text-right">
                <b className="block whitespace-nowrap">{xp(player.weekXp)}</b>
                <span className="text-xs text-muted-foreground">
                  {player.deliveries} deliveries
                </span>
              </span>
            </li>
          ))}
        </ol>
      </Panel>
    </AppShell>
  );
}
