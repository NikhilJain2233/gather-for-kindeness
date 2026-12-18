/**
 * Illustrated neighbourhood map (not real geography). Positions come from the
 * x/y on each donation and shelter, on a 360×250 grid.
 * To use a real map later, swap this component and keep the same props.
 */
import { House, Package } from "lucide-react";

import type { Donation, Shelter } from "@/game/types";

const YOU = { x: 95, y: 150 };

export function LocalityMap({
  donations,
  shelters,
  selectedSpot,
  onSelect,
}: {
  donations: Donation[];
  shelters: Shelter[];
  selectedSpot: string | null;
  onSelect: (spot: string) => void;
}) {
  const target =
    donations.find((d) => `pickup-${d.id}` === selectedSpot) ??
    shelters.find((s) => `shelter-${s.id}` === selectedSpot);

  const pinProps = (spot: string, label: string) => ({
    role: "button" as const,
    tabIndex: 0,
    "aria-label": label,
    "aria-pressed": selectedSpot === spot,
    className: "cursor-pointer outline-hidden [&:focus-visible>circle]:stroke-ember",
    onClick: () => onSelect(spot),
    onKeyDown: (event: React.KeyboardEvent) => {
      if (event.key === "Enter" || event.key === " ") {
        event.preventDefault();
        onSelect(spot);
      }
    },
  });

  return (
    <svg
      viewBox="0 0 360 250"
      role="group"
      aria-label="Locality map with pickups and shelters"
      className="block w-full rounded-lg"
    >
      <rect width="360" height="250" className="fill-muted" />
      {/* Roads */}
      <g className="stroke-card" strokeWidth="12" strokeLinecap="round">
        <path d="M0 122H360M112 0V250M243 0V250" />
      </g>
      {/* Blocks and parks */}
      <g className="fill-card stroke-border" strokeWidth="1">
        <rect x="126" y="14" width="104" height="94" rx="10" />
        <rect x="256" y="14" width="90" height="94" rx="10" />
        <rect x="14" y="136" width="84" height="100" rx="10" />
        <rect x="126" y="136" width="104" height="100" rx="10" />
      </g>
      <g className="fill-secondary stroke-border" strokeWidth="1">
        <rect x="14" y="14" width="84" height="94" rx="10" />
        <rect x="256" y="136" width="90" height="100" rx="10" />
      </g>

      {target ? (
        <path
          d={`M${YOU.x} ${YOU.y}H${target.x}V${target.y}`}
          fill="none"
          strokeWidth="4"
          strokeLinejoin="round"
          strokeLinecap="round"
          strokeDasharray="1 8"
          className="stroke-info"
        />
      ) : null}

      <g>
        <circle cx={YOU.x} cy={YOU.y} r="17" className="fill-info/20" />
        <circle cx={YOU.x} cy={YOU.y} r="11" className="fill-info stroke-card" strokeWidth="2" />
        <text
          x={YOU.x}
          y={YOU.y + 3}
          textAnchor="middle"
          className="fill-info-foreground text-[8px] font-bold"
        >
          YOU
        </text>
      </g>

      {donations.map((donation) => {
        const spot = `pickup-${donation.id}`;
        const selected = selectedSpot === spot;
        return (
          <g key={spot} {...pinProps(spot, `${donation.title}, plus ${donation.xp} XP`)}>
            <circle
              cx={donation.x}
              cy={donation.y}
              r={selected ? 16 : 12}
              strokeWidth="3"
              className="fill-primary stroke-card transition-[r]"
            />
            <Package
              x={donation.x - 6}
              y={donation.y - 6}
              width={12}
              height={12}
              className="text-primary-foreground"
            />
            <text
              x={donation.x}
              y={donation.y - 20}
              textAnchor="middle"
              className="fill-foreground text-[9px] font-bold"
            >
              +{donation.xp} XP
            </text>
          </g>
        );
      })}

      {shelters.map((shelter) => {
        const spot = `shelter-${shelter.id}`;
        const selected = selectedSpot === spot;
        return (
          <g key={spot} {...pinProps(spot, `${shelter.name}${shelter.open ? "" : ", closed"}`)}>
            <circle
              cx={shelter.x}
              cy={shelter.y}
              r={selected ? 16 : 12}
              strokeWidth="3"
              className={`stroke-card transition-[r] ${shelter.open ? "fill-ember" : "fill-muted-foreground"}`}
            />
            <House
              x={shelter.x - 6}
              y={shelter.y - 6}
              width={12}
              height={12}
              className={shelter.open ? "text-ember-foreground" : "text-card"}
            />
            <text
              x={shelter.x}
              y={shelter.y - 20}
              textAnchor="middle"
              className="fill-foreground text-[9px] font-bold"
            >
              {shelter.name}
            </text>
          </g>
        );
      })}
    </svg>
  );
}
