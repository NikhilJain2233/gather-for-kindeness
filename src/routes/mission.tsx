/**
 * Page: Active mission ( /mission )
 * Steps: confirm pickup → drive to shelter (with live reroute) → confirm delivery → completed.
 */
import { createFileRoute, Link } from "@tanstack/react-router";
import {
  Camera,
  Check,
  Image as ImageIcon,
  MapPin,
  Phone,
  Timer,
  Trophy,
  Truck,
  Zap,
} from "lucide-react";
import { useEffect, useState } from "react";
import { toast } from "sonner";

import { AppShell } from "@/components/blanket/AppShell";
import { Celebration } from "@/components/blanket/Celebration";
import { CodeInput } from "@/components/blanket/CodeInput";
import { Chip, Meter, PageHeader, Panel, StatTile } from "@/components/blanket/ui";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import {
  BASE_PIECES,
  deliveryReward,
  describeItems,
  findDonation,
  findShelter,
  kmBetween,
  levelIndex,
  levelName,
  nextThreshold,
  rerouteOptions,
  shelterFits,
} from "@/game/logic";
import { useGame } from "@/game/store";
import type { Donation, Run, RunStep, Shelter } from "@/game/types";
import { pageHead } from "@/lib/page-head";
import { cn } from "@/lib/utils";

export const Route = createFileRoute("/mission")({
  head: () =>
    pageHead(
      "Active mission",
      "Verify your pickup, follow the route to the shelter and confirm the delivery to earn XP.",
    ),
  component: MissionPage,
});

const STEPS: { id: RunStep | "claimed"; label: string }[] = [
  { id: "claimed", label: "Claimed" },
  { id: "pickup", label: "Pickup" },
  { id: "en-route", label: "On the way" },
  { id: "drop-off", label: "Drop-off" },
  { id: "completed", label: "Done" },
];

function MissionPage() {
  const { state } = useGame();
  const run = state.run;
  const donation = run ? findDonation(state, run.donationId) : undefined;
  const shelter = run ? findShelter(state, run.shelterId) : undefined;

  if (!run || !donation || !shelter) {
    return (
      <AppShell>
        <PageHeader
          eyebrow="Mission"
          title="No active mission"
          description="Claim a pickup on the map to start a delivery."
          action={
            <Button asChild className="h-11 rounded-lg font-semibold">
              <Link to="/map">Explore missions</Link>
            </Button>
          }
        />
      </AppShell>
    );
  }

  const current = STEPS.findIndex((step) => step.id === run.step);

  return (
    <AppShell>
      <Panel className="mb-6">
        <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <p className="text-xs font-semibold tracking-[0.14em] text-primary uppercase">
              Active mission
            </p>
            <h1 className="text-2xl font-semibold">Winter Warmth Drive</h1>
          </div>
          {run.step === "pickup" || run.step === "en-route" ? (
            <LeaseTimer endsAt={run.leaseEndsAt} />
          ) : null}
        </div>
        <ol className="mt-5 grid grid-cols-5 gap-2">
          {STEPS.map((step, index) => {
            const done = index < current || run.step === "completed";
            const active = index === current && run.step !== "completed";
            return (
              <li key={step.id} className="min-w-0 text-center">
                <span
                  className={cn(
                    "mx-auto grid size-8 place-items-center rounded-full border-2 text-xs font-semibold",
                    done && "border-primary bg-primary text-primary-foreground",
                    active && "border-ember bg-ember-soft text-ember-soft-foreground",
                    !done && !active && "text-muted-foreground",
                  )}
                >
                  {done ? <Check className="size-4" /> : index + 1}
                </span>
                <span
                  className={cn(
                    "mt-1.5 block truncate text-xs",
                    done || active ? "font-semibold" : "text-muted-foreground",
                  )}
                >
                  {step.label}
                </span>
              </li>
            );
          })}
        </ol>
      </Panel>

      {run.step === "pickup" ? <PickupStep donation={donation} /> : null}
      {run.step === "en-route" ? (
        <EnRouteStep run={run} donation={donation} shelter={shelter} />
      ) : null}
      {run.step === "drop-off" ? <DropOffStep donation={donation} shelter={shelter} /> : null}
      {run.step === "completed" ? <CompletedStep run={run} /> : null}
    </AppShell>
  );
}

/** Counts down the 45 minutes a claimed pickup is held for this volunteer. */
function LeaseTimer({ endsAt }: { endsAt: number }) {
  const [now, setNow] = useState<number | null>(null);
  useEffect(() => {
    setNow(Date.now());
    const timer = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, []);
  const seconds = now === null ? 45 * 60 : Math.max(0, Math.round((endsAt - now) / 1000));
  const text = `${String(Math.floor(seconds / 60)).padStart(2, "0")}:${String(seconds % 60).padStart(2, "0")}`;
  return (
    <Chip tone="info" className="self-start px-3 py-1.5 text-sm sm:self-auto">
      <Timer /> Held for you · {text}
    </Chip>
  );
}

function PickupStep({ donation }: { donation: Donation }) {
  const { actions } = useGame();
  const [code, setCode] = useState("");

  const verify = () => {
    const result = actions.verifyPickup(code);
    if (!result.ok) toast.error("That code doesn’t match. Ask the donor for their six digits.");
  };

  return (
    <Panel className="mx-auto max-w-xl animate-rise">
      <div className="text-center">
        <h2 className="text-2xl font-semibold">Confirm your pickup</h2>
        <p className="mt-1 text-muted-foreground">Ask the donor for their six-digit code.</p>
      </div>

      <div className="mt-5 rounded-xl border bg-background/60 p-4">
        <p className="text-xs text-muted-foreground">Donor pickup</p>
        <div className="mt-1 flex items-center justify-between gap-3">
          <b className="truncate">{donation.area}</b>
          <Chip>Bundle #BR-{donation.id}</Chip>
        </div>
        {/* Sample address. The real one comes from the donor's registration. */}
        <p className="mt-2 flex items-center gap-2 text-sm text-muted-foreground">
          <MapPin className="size-4 shrink-0" /> Flat 12, near the temple gate
        </p>
        <p className="mt-1 flex items-center gap-2 text-sm text-muted-foreground">
          <Phone className="size-4 shrink-0" /> +91 98765 43210
        </p>
        <div className="mt-4 grid grid-cols-2 gap-3">
          <StatTile value={donation.blankets} label="Blankets" />
          <StatTile value={donation.jackets} label="Jackets" />
        </div>
      </div>

      <div className="mt-5 flex items-center justify-between gap-3">
        <p className="text-sm font-semibold">Six-digit pickup code</p>
        <Button variant="ghost" size="sm" onClick={() => setCode(donation.code)}>
          Use demo code
        </Button>
      </div>
      <div className="mt-2">
        <CodeInput value={code} onChange={setCode} label="Pickup code" />
      </div>

      <Button className="mt-5 h-12 w-full rounded-lg text-base font-semibold" onClick={verify}>
        Verify pickup
      </Button>
      <Button
        asChild
        variant="outline"
        className="mt-2 h-11 w-full rounded-lg font-semibold"
        onClick={() => actions.release()}
      >
        <Link to="/map">Release this mission</Link>
      </Button>
    </Panel>
  );
}

function EnRouteStep({
  run,
  donation,
  shelter,
}: {
  run: Run;
  donation: Donation;
  shelter: Shelter;
}) {
  const { state, actions } = useGame();
  const fits = shelterFits(shelter, donation);
  const options = rerouteOptions(state);

  const accept = (shelterId: string) => {
    const result = actions.acceptReroute(shelterId);
    if (result.ok) toast.success("Route updated. +50 flexibility XP on delivery.");
    else toast.error("That shelter can’t take these items any more.");
  };

  if (fits) {
    return (
      <Panel className="mx-auto max-w-xl animate-rise">
        <Chip tone="info">En route</Chip>
        <h2 className="mt-2 text-2xl font-semibold">Heading to {shelter.name}</h2>
        <p className="mt-1 text-muted-foreground">
          Cargo: {describeItems(donation)} • {kmBetween(shelter, donation)} km
        </p>
        <div aria-hidden="true" className="relative my-6 h-12 overflow-hidden rounded-lg bg-muted">
          <span className="absolute inset-x-3 top-1/2 border-t-4 border-dashed border-info/60" />
          <Truck className="absolute top-3 size-6 animate-van-drive text-primary" />
        </div>
        <Button
          className="h-12 w-full rounded-lg text-base font-semibold"
          onClick={() => actions.arrive()}
        >
          I’ve arrived at the shelter
        </Button>
      </Panel>
    );
  }

  return (
    <>
      <Panel className="mx-auto max-w-xl animate-rise">
        <Chip tone="ember">Plan changed</Chip>
        <h2 className="mt-2 text-2xl font-semibold">{shelter.name} can’t take this donation</h2>
        <p className="mt-1 text-muted-foreground">
          The shelter updated what it needs while you were on the way.
        </p>
        <Button
          className="mt-5 h-12 w-full rounded-lg text-base font-semibold"
          onClick={() => actions.setRerouteDismissed(false)}
        >
          See route options
        </Button>
      </Panel>

      <Dialog
        open={!run.rerouteDismissed}
        onOpenChange={(open) => actions.setRerouteDismissed(!open)}
      >
        <DialogContent className="max-w-lg rounded-xl">
          <DialogHeader>
            <p className="mb-2 rounded-lg bg-ember-soft px-3 py-2 text-left text-sm text-ember-soft-foreground">
              <b>Live route opportunity</b>
              <span className="block text-xs">
                Dynamic dispatch • a nearby shelter needs these items
              </span>
            </p>
            <DialogTitle className="text-left font-display text-2xl font-semibold">
              Mission update!
            </DialogTitle>
            <DialogDescription className="text-left">
              {shelter.name} has updated its requirements.{" "}
              {options.length > 0
                ? "We found another shelter nearby that needs these items."
                : "No other shelter fits right now. Keep the items safe and we’ll alert you."}
            </DialogDescription>
          </DialogHeader>

          {options.map((option) => (
            <div key={option.id}>
              <div className="grid grid-cols-2 gap-3">
                <div className="rounded-lg border p-3">
                  <p className="text-xs text-muted-foreground">Original</p>
                  <p className="font-semibold line-through">{shelter.name}</p>
                  <Chip tone="muted" className="mt-1">
                    No longer needed
                  </Chip>
                  <p className="mt-2 text-sm text-muted-foreground">
                    {kmBetween(shelter, donation)} km
                  </p>
                </div>
                <div className="rounded-lg border border-primary bg-secondary p-3">
                  <p className="text-xs text-muted-foreground">Suggested</p>
                  <p className="font-semibold">{option.name}</p>
                  <Chip tone="ember" className="mt-1">
                    Urgent need
                  </Chip>
                  <p className="mt-2 text-sm text-muted-foreground">
                    {kmBetween(option, donation)} km · needs {option.blanketsNeeded} blankets
                  </p>
                </div>
              </div>
              <Chip className="mt-3">
                <Zap /> +50 flexibility XP
              </Chip>
              <Button
                className="mt-3 h-11 w-full rounded-lg font-semibold"
                onClick={() => accept(option.id)}
              >
                Accept new route to {option.name}
              </Button>
            </div>
          ))}
        </DialogContent>
      </Dialog>
    </>
  );
}

function DropOffStep({ donation, shelter }: { donation: Donation; shelter: Shelter }) {
  const { actions } = useGame();
  const [code, setCode] = useState("");
  /** "sample" for the demo photo, otherwise a preview address of the chosen file. */
  const [photo, setPhoto] = useState<string | null>(null);

  const verify = () => {
    const result = actions.verifyDelivery(code, photo !== null);
    if (result.ok) return;
    const messages = {
      "wrong-code": "The coordinator code doesn’t match.",
      "no-photo": "Add a delivery photo to continue.",
      "shelter-changed": "That shelter changed. Pick another.",
      "no-run": "This mission is no longer active.",
    } as const;
    toast.error(messages[result.reason]);
  };

  return (
    <div className="grid animate-rise gap-6 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.2fr)]">
      <Panel>
        <Chip tone="info">Shelter drop-off</Chip>
        <h2 className="mt-2 text-2xl font-semibold">Complete your delivery</h2>
        <p className="mt-1 text-muted-foreground">
          Confirm the handover with the coordinator and add a photo for your XP.
        </p>
        <div className="mt-5 rounded-xl border bg-background/60 p-4">
          <p className="text-xs text-muted-foreground">Shelter</p>
          <div className="mt-1 flex items-center justify-between gap-3">
            <b className="truncate">{shelter.name}</b>
            <Chip>Bundle #BR-{donation.id}</Chip>
          </div>
        </div>
        <div className="mt-3 rounded-xl bg-mint-gradient p-4">
          <p className="text-xs text-muted-foreground">Community impact</p>
          <p className="font-semibold">
            You’re helping keep {donation.blankets + donation.jackets} people warm.
          </p>
          <p className="text-sm text-muted-foreground">+150 XP on delivery confirmation</p>
        </div>
      </Panel>

      <Panel>
        <h3 className="text-lg font-semibold">Coordinator verification code</h3>
        <div className="mt-1 flex items-center justify-between gap-3">
          <p className="text-sm text-muted-foreground">
            Enter the six digits from the shelter coordinator.
          </p>
          <Button variant="ghost" size="sm" onClick={() => setCode(shelter.code)}>
            Use demo code
          </Button>
        </div>
        <div className="mt-3">
          <CodeInput value={code} onChange={setCode} label="Coordinator code" />
        </div>

        <div className="mt-6 flex items-center gap-2">
          <h3 className="text-lg font-semibold">Photo proof of delivery</h3>
          <Chip tone="ember">Required</Chip>
        </div>
        <label className="mt-3 flex min-h-32 cursor-pointer flex-col items-center justify-center gap-2 rounded-xl border-2 border-dashed p-5 text-center text-sm text-muted-foreground transition-colors hover:border-primary/60 focus-within:border-primary">
          {photo === null ? (
            <>
              <Camera className="size-7" />
              Tap to add a photo (JPG or PNG)
            </>
          ) : photo === "sample" ? (
            <>
              <ImageIcon className="size-7 text-primary" />
              Sample drop-off photo added
            </>
          ) : (
            <img src={photo} alt="Delivery photo" className="max-h-40 rounded-lg" />
          )}
          <input
            type="file"
            accept="image/*"
            className="sr-only"
            aria-label="Delivery photo"
            onChange={(event) => {
              const file = event.target.files?.[0];
              if (file) setPhoto(URL.createObjectURL(file));
            }}
          />
        </label>
        <Button variant="outline" className="mt-2 rounded-lg" onClick={() => setPhoto("sample")}>
          Use sample drop-off photo
        </Button>

        <Button className="mt-5 h-12 w-full rounded-lg text-base font-semibold" onClick={verify}>
          Verify delivery
        </Button>
      </Panel>
    </div>
  );
}

function CompletedStep({ run }: { run: Run }) {
  const { state, actions } = useGame();
  const goal = nextThreshold(state.xp);
  const total = state.pieces + BASE_PIECES;

  return (
    <>
      <Celebration />
      <Panel className="mx-auto max-w-3xl animate-rise overflow-hidden p-0 sm:p-0">
        <div className="bg-brand-gradient px-6 py-8 text-primary-foreground sm:px-8">
          <span className="inline-flex rounded-full bg-ember px-2.5 py-0.5 text-xs font-semibold text-ember-foreground">
            {run.leveledUp ? "Level up unlocked" : "Mission complete"}
          </span>
          <h2 className="mt-3 text-3xl font-semibold sm:text-4xl">Mission completed</h2>
          <p className="mt-1 text-primary-foreground/85">You made a real difference today.</p>
        </div>

        <div className="space-y-6 p-6 sm:p-8">
          <div className="flex items-center gap-4">
            <span className="grid size-20 shrink-0 place-items-center rounded-full bg-ember-gradient text-ember-foreground shadow-lg">
              <Trophy className="size-10" />
            </span>
            <div className="min-w-0 flex-1">
              <div className="flex items-center justify-between gap-3 text-sm">
                <span className="text-muted-foreground">
                  Level {levelIndex(state.xp) + 1} • {levelName(state.xp)}
                </span>
                <b>
                  {state.xp} / {goal} XP
                </b>
              </div>
              <Meter value={state.xp / goal} label="Level progress" className="mt-2 h-3" />
              {run.leveledUp ? (
                <p className="mt-1 text-sm font-semibold text-primary">
                  Promoted to {levelName(state.xp)}
                </p>
              ) : null}
            </div>
          </div>

          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            <StatTile value={`+${deliveryReward(run)}`} label="XP earned" />
            <StatTile value="+30" label="Coins" />
            <StatTile value="+1" label="Badge" />
            <StatTile value={state.runs} label="Missions done" />
          </div>

          <div className="grid gap-3 sm:grid-cols-2">
            <div className="rounded-xl border p-4">
              <Chip tone="ember">Epic</Chip>
              <h3 className="mt-2 text-lg font-semibold">Winter Guardian</h3>
              <p className="text-sm text-muted-foreground">
                {run.rerouted
                  ? "For adapting mid-route to help a shelter in need."
                  : "For completing a winter relief delivery."}
              </p>
            </div>
            <div className="rounded-xl bg-mint-gradient p-4">
              <Chip>Milestone reached</Chip>
              <h3 className="mt-2 text-lg font-semibold">
                {total >= 100 ? "Winter Relief Champion" : "Winter Relief Rookie"}
              </h3>
              <p className="text-sm text-muted-foreground">
                {total} blankets and jackets delivered
              </p>
            </div>
          </div>

          <div className="flex flex-wrap gap-3">
            <Button
              asChild
              className="h-11 rounded-lg font-semibold"
              onClick={actions.closeMission}
            >
              <Link to="/map">Explore more missions</Link>
            </Button>
            <Button
              asChild
              variant="outline"
              className="h-11 rounded-lg font-semibold"
              onClick={actions.closeMission}
            >
              <Link to="/achievements">View my achievements</Link>
            </Button>
            <Button
              asChild
              variant="outline"
              className="h-11 rounded-lg font-semibold"
              onClick={actions.closeMission}
            >
              <Link to="/dashboard">Dashboard</Link>
            </Button>
          </div>
        </div>
      </Panel>
    </>
  );
}
