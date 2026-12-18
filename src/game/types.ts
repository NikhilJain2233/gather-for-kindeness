/**
 * Data shapes for Blanket Run.
 * These mirror what a backend would return, so swapping the demo data for real
 * API responses only touches src/game/store.tsx.
 */

export type MissionLevel = "Easy" | "Medium" | "Urgent";

/** AVAILABLE → CLAIMED → DELIVERED, or TAKEN when another volunteer got it first. */
export type DonationStatus = "AVAILABLE" | "TAKEN" | "CLAIMED" | "DELIVERED";

export interface Donation {
  id: number;
  title: string;
  /** Neighbourhood shown publicly. The exact address is only shown after claiming. */
  area: string;
  blankets: number;
  jackets: number;
  km: number;
  xp: number;
  level: MissionLevel;
  /** Position on the 360×250 locality map. */
  x: number;
  y: number;
  status: DonationStatus;
  /** Six-digit code the donor gives the volunteer at the door. */
  code: string;
  /** True when the signed-in person registered this donation. */
  mine: boolean;
}

export interface Shelter {
  id: string;
  name: string;
  x: number;
  y: number;
  blanketsTotal: number;
  blanketsNeeded: number;
  jacketsTotal: number;
  jacketsNeeded: number;
  open: boolean;
  /** Six-digit code the shelter coordinator gives at drop-off. */
  code: string;
}

export type RunStep = "pickup" | "en-route" | "drop-off" | "completed";

/** The volunteer's active mission. Only one at a time. */
export interface Run {
  donationId: number;
  shelterId: string;
  step: RunStep;
  /** True once the volunteer accepted a new shelter mid-route. */
  rerouted: boolean;
  /** True when the reroute dialog was closed without choosing. */
  rerouteDismissed: boolean;
  leveledUp: boolean;
  /** Timestamp (ms) when the claim expires if the pickup isn't delivered. */
  leaseEndsAt: number;
}

export type ChannelId = "general" | "announcements" | "help" | "local" | "winter" | "team";

export interface Message {
  id: number;
  author: string;
  role: string;
  time: string;
  text: string;
  channel: ChannelId;
}

export interface Player {
  name: string;
  weekXp: number;
  level: number;
  title: string;
  deliveries: number;
  isMe: boolean;
}

export interface GameState {
  xp: number;
  coins: number;
  weekXp: number;
  /** Deliveries completed this session. */
  runs: number;
  /** Blankets + jackets delivered this session. */
  pieces: number;
  reroutes: number;
  donated: number;
  posts: number;
  explored: number;
  donations: Donation[];
  shelters: Shelter[];
  messages: Message[];
  run: Run | null;
}

/** Every action returns the next state, plus a reason when it was refused. */
export type Result<R extends string> =
  { ok: true; state: GameState } | { ok: false; reason: R; state: GameState };
