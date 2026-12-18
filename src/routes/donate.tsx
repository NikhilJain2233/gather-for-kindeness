/** Page: Donate ( /donate ) — register blankets and jackets for pickup and track them. */
import { createFileRoute } from "@tanstack/react-router";
import { CalendarCheck, Handshake, House, Lock, Truck } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { AppShell } from "@/components/blanket/AppShell";
import { Chip, PageHeader, Panel, Stepper } from "@/components/blanket/ui";
import { Button } from "@/components/ui/button";
import { DONATION_XP, MAX_ITEMS_PER_DONATION, describeItems, donationStage } from "@/game/logic";
import { useGame } from "@/game/store";
import { pageHead } from "@/lib/page-head";
import { cn } from "@/lib/utils";

export const Route = createFileRoute("/donate")({
  head: () =>
    pageHead(
      "Donate blankets and jackets",
      "Register spare blankets and jackets for pickup and follow them all the way to a shelter.",
    ),
  component: DonatePage,
});

const WINDOWS = ["Today evening", "Tomorrow morning", "Weekend"];
const STAGES = [
  { icon: CalendarCheck, label: "Registered" },
  { icon: Truck, label: "Volunteer assigned" },
  { icon: Handshake, label: "Picked up" },
  { icon: House, label: "Delivered" },
];

const clamp = (value: number) => Math.max(0, Math.min(MAX_ITEMS_PER_DONATION, value));

function DonatePage() {
  const { state, actions } = useGame();
  const [blankets, setBlankets] = useState(4);
  const [jackets, setJackets] = useState(2);
  // Shown to the donor only for now; send it with the donation once a backend exists.
  const [pickupWindow, setPickupWindow] = useState(WINDOWS[0] ?? "");
  const mine = state.donations.filter((d) => d.mine);

  const register = () => {
    const result = actions.registerDonation({ blankets, jackets });
    if (result.ok) toast.success("Registered. +20 XP. Volunteers nearby can see it now.");
    else toast.error("Add at least one blanket or jacket.");
  };

  return (
    <AppShell>
      <PageHeader
        eyebrow="Give"
        title="Donate blankets and jackets"
        description="You earn XP and coins for every donation that reaches a shelter."
      />

      <div className="grid gap-6 lg:grid-cols-2">
        <Panel className="self-start">
          <h2 className="text-lg font-semibold">What are you giving?</h2>
          <div className="mt-4 divide-y rounded-xl border">
            <div className="flex items-center justify-between gap-3 p-4">
              <span className="font-semibold">Blankets</span>
              <Stepper
                label="Blankets"
                value={blankets}
                onChange={(delta) => setBlankets((v) => clamp(v + delta))}
              />
            </div>
            <div className="flex items-center justify-between gap-3 p-4">
              <span className="font-semibold">Jackets</span>
              <Stepper
                label="Jackets"
                value={jackets}
                onChange={(delta) => setJackets((v) => clamp(v + delta))}
              />
            </div>
          </div>

          <h2 className="mt-6 text-lg font-semibold">When can a volunteer come?</h2>
          <div className="mt-3 flex flex-wrap gap-2" role="group" aria-label="Pickup time">
            {WINDOWS.map((option) => (
              <button
                key={option}
                type="button"
                aria-pressed={pickupWindow === option}
                onClick={() => setPickupWindow(option)}
                className={cn(
                  "cursor-pointer rounded-full border px-4 py-2 text-sm font-semibold transition-colors hover:bg-accent",
                  pickupWindow === option &&
                    "border-primary bg-primary text-primary-foreground hover:bg-primary",
                )}
              >
                {option}
              </button>
            ))}
          </div>

          <Button
            className="mt-6 h-12 w-full rounded-lg text-base font-semibold shadow-lift"
            onClick={register}
          >
            Register donation (+{DONATION_XP} XP)
          </Button>
          <p className="mt-4 flex gap-2 text-sm text-muted-foreground">
            <Lock className="mt-0.5 size-4 shrink-0" />
            Your exact address is shared only with the volunteer who claims it, then removed.
          </p>
        </Panel>

        <div className="min-w-0">
          <h2 className="mb-3 text-lg font-semibold">Your donations</h2>
          {mine.length === 0 ? (
            <div className="rounded-xl border-2 border-dashed p-8 text-center text-muted-foreground">
              No donations yet.
            </div>
          ) : (
            <ul className="space-y-4">
              {mine.map((donation) => {
                const stage = donationStage(state, donation);
                return (
                  <li key={donation.id}>
                    <Panel>
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <b>{describeItems(donation)}</b>
                        <Chip tone="ember">Pickup code {donation.code}</Chip>
                      </div>
                      <p className="mt-1 text-sm text-muted-foreground">
                        {donation.area} · give this code to your volunteer at the door
                      </p>
                      <ol className="mt-5 grid grid-cols-4 gap-2 text-center text-xs">
                        {STAGES.map((item, index) => (
                          <li
                            key={item.label}
                            className={cn(
                              index <= stage ? "font-semibold" : "text-muted-foreground opacity-60",
                            )}
                          >
                            <span
                              className={cn(
                                "mx-auto mb-1.5 grid size-10 place-items-center rounded-full",
                                index <= stage ? "bg-primary text-primary-foreground" : "bg-muted",
                              )}
                            >
                              <item.icon className="size-5" />
                            </span>
                            {item.label}
                          </li>
                        ))}
                      </ol>
                    </Panel>
                  </li>
                );
              })}
            </ul>
          )}
        </div>
      </div>
    </AppShell>
  );
}
