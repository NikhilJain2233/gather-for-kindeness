/** Pieces reused wherever a pickup mission is shown. */
import type { MissionLevel } from "@/game/types";

import { Chip, type ChipTone } from "./ui";

const LEVEL_TONE: Record<MissionLevel, ChipTone> = {
  Easy: "mint",
  Medium: "info",
  Urgent: "coral",
};

export function LevelChip({ level, suffix }: { level: MissionLevel; suffix?: string }) {
  return (
    <Chip tone={LEVEL_TONE[level]}>
      {level}
      {suffix ? ` ${suffix}` : ""}
    </Chip>
  );
}

export function XpTag({ xp }: { xp: number }) {
  return <span className="text-sm font-semibold text-primary">+{xp} XP</span>;
}
