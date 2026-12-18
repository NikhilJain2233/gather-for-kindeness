/** Page: Welcome and sign-in ( / ) */
import { createFileRoute, useNavigate } from "@tanstack/react-router";
import { ArrowRight, Sparkles, Trophy } from "lucide-react";
import type { FormEvent } from "react";
import { toast } from "sonner";

import heroImage from "@/assets/blanket-run-hero.jpg";
import { Logo } from "@/components/blanket/Logo";
import { Chip } from "@/components/blanket/ui";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { ME } from "@/game/seed";
import { pageHead } from "@/lib/page-head";

export const Route = createFileRoute("/")({
  head: () =>
    pageHead(
      "Turn kindness into action",
      "Join donors and volunteers moving blankets and jackets from homes to shelters. Complete missions, earn XP and keep your neighbourhood warm.",
    ),
  component: WelcomePage,
});

const STATS = [
  { value: "12,000+", label: "blankets distributed" },
  { value: "850+", label: "active volunteers" },
  { value: "120+", label: "community missions" },
];

function WelcomePage() {
  const navigate = useNavigate();

  // Demo sign-in: no account check yet. Connect real sign-in here.
  const signIn = (event: FormEvent) => {
    event.preventDefault();
    void navigate({ to: "/dashboard" });
  };

  return (
    <div className="min-h-screen bg-background lg:grid lg:grid-cols-[minmax(0,1.15fr)_minmax(0,1fr)]">
      {/* Brand side */}
      <section className="relative flex flex-col justify-between gap-10 overflow-hidden bg-brand-gradient px-6 py-8 text-primary-foreground sm:px-10 lg:min-h-screen lg:px-14 lg:py-12">
        <Logo className="[&_rect:first-child]:fill-white/15" />

        <div className="max-w-xl">
          <span className="inline-flex items-center gap-1.5 rounded-full bg-white/15 px-3 py-1 text-xs font-bold tracking-wide uppercase backdrop-blur-sm">
            <Sparkles className="size-3.5" /> Social impact season 4
          </span>
          <h1 className="mt-5 text-5xl leading-[1.02] font-extrabold sm:text-6xl">
            Turn kindness <span className="text-ember">into action.</span>
          </h1>
          <p className="mt-4 max-w-md text-lg text-primary-foreground/85">
            Join a community that makes every small action count. Pick up spare blankets, deliver
            them to shelters, and level up as you go.
          </p>

          <div className="relative mt-8">
            <img
              src={heroImage}
              alt="Volunteers loading folded blankets into a van on a snowy evening"
              width={1472}
              height={1104}
              fetchPriority="high"
              className="aspect-[16/10] w-full rounded-3xl object-cover shadow-lift ring-1 ring-white/20"
            />
            <span className="absolute top-4 left-4 inline-flex items-center gap-1.5 rounded-full bg-ember px-3 py-1.5 text-xs font-bold text-ember-foreground shadow-lg">
              <Trophy className="size-3.5" /> Winter Warrior +150 XP
            </span>
          </div>
        </div>

        <dl className="grid max-w-xl grid-cols-3 gap-3">
          {STATS.map((stat) => (
            <div key={stat.label} className="rounded-2xl bg-white/10 px-3 py-4 backdrop-blur-sm">
              <dd className="font-display text-2xl font-extrabold sm:text-3xl">{stat.value}</dd>
              <dt className="mt-1 text-xs text-primary-foreground/80 sm:text-sm">{stat.label}</dt>
            </div>
          ))}
        </dl>
      </section>

      {/* Sign-in side */}
      <section className="flex items-center justify-center px-6 py-12 sm:px-10">
        <div className="w-full max-w-md">
          <Chip tone="ember">Demo preview</Chip>
          <h2 className="mt-3 text-3xl font-extrabold">Welcome back</h2>
          <p className="mt-2 text-muted-foreground">
            Sign in to continue your active missions and earn XP.
          </p>

          <form onSubmit={signIn} className="mt-8 space-y-5">
            <div className="space-y-2">
              <Label htmlFor="email">Email</Label>
              <Input
                id="email"
                type="email"
                autoComplete="email"
                defaultValue={ME.email}
                className="h-12 rounded-xl bg-card"
              />
            </div>
            <div className="space-y-2">
              <Label htmlFor="password">Password</Label>
              <Input
                id="password"
                type="password"
                autoComplete="current-password"
                defaultValue="demo-password"
                className="h-12 rounded-xl bg-card"
              />
            </div>
            <Button
              type="submit"
              className="h-12 w-full rounded-xl text-base font-bold shadow-lift"
            >
              Log in <ArrowRight />
            </Button>
          </form>

          <div className="my-6 flex items-center gap-3 text-xs text-muted-foreground">
            <span className="h-px flex-1 bg-border" /> or <span className="h-px flex-1 bg-border" />
          </div>

          <Button
            type="button"
            variant="outline"
            className="h-12 w-full rounded-xl bg-card text-base font-semibold"
            onClick={() => toast("This is a demo. Use Log in.")}
          >
            Continue with Google
          </Button>

          <p className="mt-6 text-center text-sm text-muted-foreground">
            New to Blanket Run?{" "}
            <button
              type="button"
              className="cursor-pointer font-bold text-primary underline-offset-4 hover:underline"
              onClick={() => toast("Sign-up is not part of this preview yet.")}
            >
              Create an account
            </button>
          </p>
        </div>
      </section>
    </div>
  );
}
