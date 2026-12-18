/** Page: Shelter needs ( /shelters ) — shelter staff update what they still need. */
import { createFileRoute } from "@tanstack/react-router";

import { AppShell } from "@/components/blanket/AppShell";
import { Chip, Meter, PageHeader, Panel, Stepper } from "@/components/blanket/ui";
import { Switch } from "@/components/ui/switch";
import { shelterFillRatio } from "@/game/logic";
import { useGame } from "@/game/store";
import { pageHead } from "@/lib/page-head";

export const Route = createFileRoute("/shelters")({
  head: () =>
    pageHead(
      "Shelter needs",
      "Live board of what each shelter still needs. Volunteers are rerouted when needs change.",
    ),
  component: SheltersPage,
});

function SheltersPage() {
  const { state, actions } = useGame();

  return (
    <AppShell>
      <PageHeader
        eyebrow="Shelters"
        title="Shelter needs"
        description="Shelter staff update these live. Volunteers on the way are rerouted if their donation no longer fits. Try closing Hope Shelter during a mission."
      />

      <div className="grid gap-6 md:grid-cols-2">
        {state.shelters.map((shelter) => {
          const filled = Math.round(shelterFillRatio(shelter) * 100);
          return (
            <Panel key={shelter.id}>
              <div className="flex items-center justify-between gap-3">
                <div className="min-w-0">
                  <h2 className="truncate text-xl font-semibold">{shelter.name}</h2>
                  <Chip tone={shelter.open ? "mint" : "muted"} className="mt-1">
                    {shelter.open ? "Open for deliveries" : "Closed"}
                  </Chip>
                </div>
                <label className="flex shrink-0 items-center gap-2 text-sm font-semibold">
                  Open
                  <Switch
                    checked={shelter.open}
                    onCheckedChange={() => actions.toggleShelterOpen(shelter.id)}
                    aria-label={`${shelter.name} open`}
                  />
                </label>
              </div>

              <div className="mt-5 flex items-center justify-between text-sm">
                <span className="text-muted-foreground">Stocked</span>
                <b>{filled}%</b>
              </div>
              <Meter
                value={shelterFillRatio(shelter)}
                label={`${shelter.name} stock level`}
                className="mt-2 h-3"
              />

              <div className="mt-5 divide-y rounded-xl border">
                <div className="flex items-center justify-between gap-3 p-4">
                  <span className="text-sm font-semibold">
                    Blankets still needed
                    <span className="block text-xs font-normal text-muted-foreground">
                      of {shelter.blanketsTotal}
                    </span>
                  </span>
                  <Stepper
                    label={`blankets needed at ${shelter.name}`}
                    value={shelter.blanketsNeeded}
                    onChange={(delta) => actions.adjustShelterNeed(shelter.id, "blankets", delta)}
                  />
                </div>
                <div className="flex items-center justify-between gap-3 p-4">
                  <span className="text-sm font-semibold">
                    Jackets still needed
                    <span className="block text-xs font-normal text-muted-foreground">
                      of {shelter.jacketsTotal}
                    </span>
                  </span>
                  <Stepper
                    label={`jackets needed at ${shelter.name}`}
                    value={shelter.jacketsNeeded}
                    onChange={(delta) => actions.adjustShelterNeed(shelter.id, "jackets", delta)}
                  />
                </div>
              </div>

              <p className="mt-4 text-sm text-muted-foreground">
                Coordinator code for deliveries:{" "}
                <b className="font-display tracking-widest text-foreground">{shelter.code}</b>
              </p>
            </Panel>
          );
        })}
      </div>
    </AppShell>
  );
}
