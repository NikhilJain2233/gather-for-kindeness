/** Page: Explore map ( /map ) — find pickups and shelters, then claim a mission. */
import { createFileRoute } from "@tanstack/react-router";
import { Navigation } from "lucide-react";
import { toast } from "sonner";
import { z } from "zod";

import { AppShell } from "@/components/blanket/AppShell";
import { LocalityMap } from "@/components/blanket/LocalityMap";
import { LevelChip, XpTag } from "@/components/blanket/mission-bits";
import { Chip, Meter, PageHeader, Panel } from "@/components/blanket/ui";
import { Button } from "@/components/ui/button";
import { describeItems, shelterFillRatio, sheltersFor } from "@/game/logic";
import { ME } from "@/game/seed";
import { useGame } from "@/game/store";
import { pageHead } from "@/lib/page-head";
import { cn } from "@/lib/utils";

// The filter and the selected spot live in the page address, so a link can open a spot directly.
const searchSchema = z.object({
  filter: z.string().optional(),
  spot: z.string().optional(),
});

export const Route = createFileRoute("/map")({
  validateSearch: searchSchema,
  head: () =>
    pageHead(
      "Explore map",
      "Discover blanket pickups, shelters and live XP missions in your neighbourhood.",
    ),
  component: MapPage,
});

const FILTERS = [
  { id: "all", label: "All" },
  { id: "pickups", label: "Pickups" },
  { id: "shelters", label: "Shelters" },
] as const;

function MapPage() {
  const { state, actions } = useGame();
  const search = Route.useSearch();
  const navigate = Route.useNavigate();

  const filter = FILTERS.find((f) => f.id === search.filter)?.id ?? "all";
  const available = state.donations.filter((d) => d.status === "AVAILABLE");
  const pickups = filter === "shelters" ? [] : available;
  const shelters = filter === "pickups" ? [] : state.shelters;

  const selectedPickup = available.find((d) => `pickup-${d.id}` === search.spot);
  const selectedShelter = state.shelters.find((s) => `shelter-${s.id}` === search.spot);
  const selectedSpot = selectedPickup || selectedShelter ? (search.spot ?? null) : null;

  const setSearch = (next: { filter?: string; spot?: string }) =>
    void navigate({ to: ".", search: next, replace: true });

  const select = (spot: string) => {
    actions.markExplored();
    setSearch({ ...(filter === "all" ? {} : { filter }), spot });
  };

  const claim = (donationId: number) => {
    const result = actions.claim(donationId);
    if (result.ok) {
      toast.success("Mission accepted. The exact address is now visible.");
      void navigate({ to: "/mission" });
      return;
    }
    const messages = {
      taken: "Someone just grabbed this one.",
      busy: "Finish or release your active mission first.",
      "no-shelter": "No shelter can take all of this right now.",
      missing: "This pickup is no longer listed.",
    } as const;
    toast.error(messages[result.reason]);
  };

  const simulateRival = (donationId: number) => {
    actions.rivalTakes(donationId);
    setSearch(filter === "all" ? {} : { filter });
    toast(`Someone just grabbed this one. ${available.length - 1} more nearby.`);
  };

  const spotCard = (active: boolean) =>
    cn(
      "w-full cursor-pointer rounded-xl border bg-card p-4 text-left shadow-card transition-colors hover:border-primary/50 focus-visible:outline-hidden focus-visible:ring-3 focus-visible:ring-ring",
      active && "border-primary bg-secondary",
    );

  return (
    <AppShell>
      <PageHeader
        eyebrow="Explore"
        title="Explore locality map"
        description="Discover pickups, shelters and live XP missions in your neighbourhood."
      />

      <div className="grid gap-6 lg:grid-cols-[minmax(0,0.8fr)_minmax(0,1.4fr)]">
        {/* Spot list */}
        <div className="order-2 min-w-0 space-y-3 lg:order-1">
          <Panel>
            <p className="text-xs text-muted-foreground">Active locality</p>
            <div className="mt-1 flex items-center justify-between gap-3">
              <h2 className="truncate text-xl font-semibold">{ME.locality}</h2>
              <Chip>{available.length + state.shelters.length} live spots</Chip>
            </div>
            <div className="mt-4 flex flex-wrap gap-2" role="group" aria-label="Filter spots">
              {FILTERS.map((item) => (
                <button
                  key={item.id}
                  type="button"
                  aria-pressed={filter === item.id}
                  onClick={() => setSearch(item.id === "all" ? {} : { filter: item.id })}
                  className={cn(
                    "cursor-pointer rounded-full border px-4 py-1.5 text-sm font-semibold transition-colors hover:bg-accent",
                    filter === item.id &&
                      "border-primary bg-primary text-primary-foreground hover:bg-primary",
                  )}
                >
                  {item.label}
                </button>
              ))}
            </div>
          </Panel>

          {pickups.map((donation) => (
            <button
              key={donation.id}
              type="button"
              aria-pressed={selectedSpot === `pickup-${donation.id}`}
              onClick={() => select(`pickup-${donation.id}`)}
              className={spotCard(selectedSpot === `pickup-${donation.id}`)}
            >
              <span className="flex items-center justify-between">
                <LevelChip level={donation.level} suffix="pickup" />
                <XpTag xp={donation.xp} />
              </span>
              <b className="mt-2 block">{donation.title}</b>
              <span className="text-sm text-muted-foreground">
                {donation.km} km · {donation.blankets} blankets ready
              </span>
            </button>
          ))}

          {shelters.map((shelter) => (
            <button
              key={shelter.id}
              type="button"
              aria-pressed={selectedSpot === `shelter-${shelter.id}`}
              onClick={() => select(`shelter-${shelter.id}`)}
              className={spotCard(selectedSpot === `shelter-${shelter.id}`)}
            >
              <Chip tone={shelter.open ? "ember" : "muted"}>
                {shelter.open ? "Shelter" : "Closed"}
              </Chip>
              <b className="mt-2 block">{shelter.name}</b>
              <span className="text-sm text-muted-foreground">
                Needs {shelter.blanketsNeeded} blankets · {shelter.jacketsNeeded} jackets
              </span>
            </button>
          ))}

          {pickups.length + shelters.length === 0 ? (
            <p className="px-1 text-muted-foreground">No spots match.</p>
          ) : null}
        </div>

        {/* Map and details */}
        <div className="order-1 min-w-0 space-y-4 lg:order-2">
          <Panel className="p-3 sm:p-3">
            <LocalityMap
              donations={pickups}
              shelters={shelters}
              selectedSpot={selectedSpot}
              onSelect={select}
            />
          </Panel>

          <Panel>
            {selectedPickup ? (
              <div>
                <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
                  <div className="min-w-0">
                    <div className="flex flex-wrap items-center gap-2">
                      <h3 className="text-xl font-semibold">{selectedPickup.title}</h3>
                      <Chip>+{selectedPickup.xp} XP</Chip>
                    </div>
                    <p className="mt-1 text-sm text-muted-foreground">
                      {selectedPickup.km} km away · {describeItems(selectedPickup)} ready · exact
                      address after you claim
                    </p>
                  </div>
                  {sheltersFor(state, selectedPickup).length > 0 ? (
                    <Button
                      className="h-11 shrink-0 rounded-lg font-semibold shadow-lift"
                      onClick={() => claim(selectedPickup.id)}
                    >
                      <Navigation /> Claim &amp; navigate
                    </Button>
                  ) : null}
                </div>
                {sheltersFor(state, selectedPickup).length === 0 ? (
                  <p className="mt-3 font-semibold">No shelter can take all of this right now.</p>
                ) : null}
                <Button
                  variant="ghost"
                  size="sm"
                  className="mt-4 rounded-lg text-muted-foreground"
                  onClick={() => simulateRival(selectedPickup.id)}
                >
                  Demo: another volunteer taps first
                </Button>
              </div>
            ) : selectedShelter ? (
              <div>
                <h3 className="text-xl font-semibold">{selectedShelter.name}</h3>
                <p className="mt-1 text-sm text-muted-foreground">
                  Needs {selectedShelter.blanketsNeeded} blankets and{" "}
                  {selectedShelter.jacketsNeeded} jackets.
                  {selectedShelter.open ? "" : " Currently closed."}
                </p>
                <Meter
                  value={shelterFillRatio(selectedShelter)}
                  label={`${selectedShelter.name} stock level`}
                  className="mt-4"
                />
              </div>
            ) : (
              <p className="text-muted-foreground">
                Tap a pin or a card to see its details and route.
              </p>
            )}
          </Panel>
        </div>
      </div>
    </AppShell>
  );
}
