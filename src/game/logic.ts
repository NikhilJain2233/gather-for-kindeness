/**
 * The rules of Blanket Run, as plain functions with no React and no network.
 * Each action takes the current state and returns the next one, so the same
 * rules can later run on a server unchanged.
 */
import { ME, OTHER_PLAYERS } from "./seed";
import type { ChannelId, Donation, GameState, Player, Result, Run, Shelter } from "./types";

// ---- Rewards -------------------------------------------------------------

export const DELIVERY_XP = 150;
export const REROUTE_BONUS_XP = 50;
export const DELIVERY_COINS = 30;
export const DONATION_XP = 20;
export const DONATION_COINS = 5;
export const FIRST_POST_XP = 15;
export const LEASE_MS = 45 * 60 * 1000;
export const MAX_ITEMS_PER_DONATION = 30;

// ---- Levels --------------------------------------------------------------

export const LEVEL_THRESHOLDS = [0, 100, 200, 330, 450, 600, 800, 1000, 1300];
export const LEVEL_NAMES = [
  "Newcomer",
  "Helper",
  "Runner",
  "Scout",
  "Route Master",
  "Community Hero",
  "Squad Lead",
  "Champion",
  "Legend",
];
const TOP_LEVEL = LEVEL_THRESHOLDS.length - 1;

/** Zero-based level for an XP total. Level shown to people is this + 1. */
export function levelIndex(xp: number): number {
  let index = 0;
  LEVEL_THRESHOLDS.forEach((threshold, k) => {
    if (xp >= threshold) index = k;
  });
  return index;
}

export function levelName(xp: number): string {
  return LEVEL_NAMES[levelIndex(xp)] ?? "Newcomer";
}

export function nextLevelName(xp: number): string {
  return LEVEL_NAMES[Math.min(levelIndex(xp) + 1, TOP_LEVEL)] ?? "Legend";
}

/** XP needed to reach the next level (stays at the top threshold once maxed). */
export function nextThreshold(xp: number): number {
  return LEVEL_THRESHOLDS[Math.min(levelIndex(xp) + 1, TOP_LEVEL)] ?? 1300;
}

// ---- Shelters and matching ----------------------------------------------

/** A shelter can take a donation only when open and it still needs every item. */
export function shelterFits(shelter: Shelter, donation: Donation): boolean {
  return (
    shelter.open &&
    shelter.blanketsNeeded >= donation.blankets &&
    shelter.jacketsNeeded >= donation.jackets
  );
}

/** 0 = nothing received yet, 1 = fully stocked. */
export function shelterFillRatio(shelter: Shelter): number {
  const total = shelter.blanketsTotal + shelter.jacketsTotal;
  if (total === 0) return 1;
  return 1 - (shelter.blanketsNeeded + shelter.jacketsNeeded) / total;
}

function mapDistance(a: { x: number; y: number }, b: { x: number; y: number }): number {
  return Math.hypot(a.x - b.x, a.y - b.y);
}

export function kmBetween(a: { x: number; y: number }, b: { x: number; y: number }): string {
  return (mapDistance(a, b) / 60 + 0.6).toFixed(1);
}

/** Shelters that can take this donation, nearest first. */
export function sheltersFor(state: GameState, donation: Donation): Shelter[] {
  return state.shelters
    .filter((shelter) => shelterFits(shelter, donation))
    .sort((a, b) => mapDistance(a, donation) - mapDistance(b, donation));
}

export function findDonation(state: GameState, id: number): Donation | undefined {
  return state.donations.find((donation) => donation.id === id);
}

export function findShelter(state: GameState, id: string): Shelter | undefined {
  return state.shelters.find((shelter) => shelter.id === id);
}

export function describeItems(donation: Pick<Donation, "blankets" | "jackets">): string {
  const jackets = donation.jackets ? ` · ${donation.jackets} jackets` : "";
  return `${donation.blankets} blankets${jackets}`;
}

// ---- Small helpers -------------------------------------------------------

function ok(state: GameState): { ok: true; state: GameState } {
  return { ok: true, state };
}

function refuse<R extends string>(state: GameState, reason: R): Result<R> {
  return { ok: false, reason, state };
}

function patchDonation(state: GameState, id: number, patch: Partial<Donation>): Donation[] {
  return state.donations.map((donation) =>
    donation.id === id ? { ...donation, ...patch } : donation,
  );
}

function patchRun(state: GameState, patch: Partial<Run>): GameState {
  return state.run ? { ...state, run: { ...state.run, ...patch } } : state;
}

// ---- Mission actions -----------------------------------------------------

/** Claim a pickup. Assigns the nearest shelter that can take all of it. */
export function claimDonation(
  state: GameState,
  donationId: number,
  now: number,
): Result<"missing" | "taken" | "no-shelter" | "busy"> {
  const donation = findDonation(state, donationId);
  if (!donation) return refuse(state, "missing");
  if (state.run && state.run.step !== "completed") return refuse(state, "busy");
  if (donation.status !== "AVAILABLE") return refuse(state, "taken");
  const shelter = sheltersFor(state, donation)[0];
  if (!shelter) return refuse(state, "no-shelter");
  return ok({
    ...state,
    donations: patchDonation(state, donationId, { status: "CLAIMED" }),
    run: {
      donationId,
      shelterId: shelter.id,
      step: "pickup",
      rerouted: false,
      rerouteDismissed: false,
      leveledUp: false,
      leaseEndsAt: now + LEASE_MS,
    },
  });
}

/** Another volunteer claimed the pickup first. */
export function markTakenByRival(state: GameState, donationId: number): GameState {
  return { ...state, donations: patchDonation(state, donationId, { status: "TAKEN" }) };
}

export function verifyPickup(state: GameState, code: string): Result<"no-run" | "wrong-code"> {
  const run = state.run;
  const donation = run ? findDonation(state, run.donationId) : undefined;
  if (!run || !donation || run.step !== "pickup") return refuse(state, "no-run");
  if (code !== donation.code) return refuse(state, "wrong-code");
  return ok(patchRun(state, { step: "en-route" }));
}

export function arriveAtShelter(state: GameState): GameState {
  return state.run?.step === "en-route" ? patchRun(state, { step: "drop-off" }) : state;
}

/** Switch to another shelter mid-route. Earns the flexibility bonus on delivery. */
export function acceptReroute(state: GameState, shelterId: string): Result<"no-run" | "no-fit"> {
  const run = state.run;
  const donation = run ? findDonation(state, run.donationId) : undefined;
  const shelter = findShelter(state, shelterId);
  if (!run || !donation) return refuse(state, "no-run");
  if (!shelter || !shelterFits(shelter, donation)) return refuse(state, "no-fit");
  return ok(patchRun(state, { shelterId, rerouted: true, rerouteDismissed: true }));
}

export function setRerouteDismissed(state: GameState, dismissed: boolean): GameState {
  return patchRun(state, { rerouteDismissed: dismissed });
}

/** Other shelters that could take the active mission's items instead. */
export function rerouteOptions(state: GameState): Shelter[] {
  const run = state.run;
  const donation = run ? findDonation(state, run.donationId) : undefined;
  if (!run || !donation) return [];
  return state.shelters.filter(
    (shelter) => shelter.id !== run.shelterId && shelterFits(shelter, donation),
  );
}

/** XP the active mission pays out on delivery. */
export function deliveryReward(run: Pick<Run, "rerouted">): number {
  return DELIVERY_XP + (run.rerouted ? REROUTE_BONUS_XP : 0);
}

/** Needs the coordinator's code and a photo. Rewards are only paid here. */
export function verifyDelivery(
  state: GameState,
  code: string,
  hasPhoto: boolean,
): Result<"no-run" | "wrong-code" | "no-photo" | "shelter-changed"> {
  const run = state.run;
  const donation = run ? findDonation(state, run.donationId) : undefined;
  const shelter = run ? findShelter(state, run.shelterId) : undefined;
  if (!run || !donation || !shelter || run.step !== "drop-off") return refuse(state, "no-run");
  if (code !== shelter.code) return refuse(state, "wrong-code");
  if (!hasPhoto) return refuse(state, "no-photo");
  if (!shelterFits(shelter, donation)) {
    return refuse(
      patchRun(state, { step: "en-route", rerouteDismissed: false }),
      "shelter-changed",
    );
  }
  const gained = deliveryReward(run);
  const levelBefore = levelIndex(state.xp);
  const xp = state.xp + gained;
  return ok({
    ...state,
    xp,
    weekXp: state.weekXp + gained,
    coins: state.coins + DELIVERY_COINS,
    runs: state.runs + 1,
    pieces: state.pieces + donation.blankets + donation.jackets,
    reroutes: state.reroutes + (run.rerouted ? 1 : 0),
    donations: patchDonation(state, donation.id, { status: "DELIVERED" }),
    shelters: state.shelters.map((s) =>
      s.id === shelter.id
        ? {
            ...s,
            blanketsNeeded: s.blanketsNeeded - donation.blankets,
            jacketsNeeded: s.jacketsNeeded - donation.jackets,
          }
        : s,
    ),
    run: { ...run, step: "completed", leveledUp: levelIndex(xp) > levelBefore },
  });
}

/** Give the pickup back so someone else can claim it. */
export function releaseMission(state: GameState): GameState {
  if (!state.run || state.run.step === "completed") return state;
  return {
    ...state,
    donations: patchDonation(state, state.run.donationId, { status: "AVAILABLE" }),
    run: null,
  };
}

/** Leave the "mission completed" screen. */
export function closeMission(state: GameState): GameState {
  return state.run?.step === "completed" ? { ...state, run: null } : state;
}

// ---- Community -----------------------------------------------------------

export function postMessage(state: GameState, channel: ChannelId, text: string): Result<"empty"> {
  const trimmed = text.trim();
  if (!trimmed) return refuse(state, "empty");
  const firstPost = state.posts === 0;
  const bonus = firstPost ? FIRST_POST_XP : 0;
  return ok({
    ...state,
    posts: state.posts + 1,
    xp: state.xp + bonus,
    weekXp: state.weekXp + bonus,
    messages: [
      ...state.messages,
      {
        id: state.messages.length + 1,
        author: ME.name,
        role: `Lv.${levelIndex(state.xp) + 1} ${levelName(state.xp)}`,
        time: "now",
        text: trimmed,
        channel,
      },
    ],
  });
}

// ---- Donating ------------------------------------------------------------

export interface DonationPlacement {
  x: number;
  y: number;
  code: string;
}

/** Register a donation for pickup. `placement` comes from the caller (map spot + door code). */
export function registerDonation(
  state: GameState,
  items: { blankets: number; jackets: number },
  placement: DonationPlacement,
): Result<"empty"> {
  if (items.blankets <= 0 && items.jackets <= 0) return refuse(state, "empty");
  const donation: Donation = {
    id: 500 + state.donations.length,
    title: "Your donation",
    area: "Your colony",
    blankets: items.blankets,
    jackets: items.jackets,
    km: 1.1,
    xp: 120,
    level: "Easy",
    x: placement.x,
    y: placement.y,
    status: "AVAILABLE",
    code: placement.code,
    mine: true,
  };
  return ok({
    ...state,
    donations: [...state.donations, donation],
    donated: state.donated + 1,
    xp: state.xp + DONATION_XP,
    weekXp: state.weekXp + DONATION_XP,
    coins: state.coins + DONATION_COINS,
  });
}

/** 0 registered · 1 volunteer assigned · 2 picked up · 3 delivered. */
export function donationStage(state: GameState, donation: Donation): number {
  if (donation.status === "DELIVERED") return 3;
  if (donation.status !== "CLAIMED") return 0;
  const pickedUp = state.run?.donationId === donation.id && state.run.step !== "pickup";
  return pickedUp ? 2 : 1;
}

// ---- Shelter staff -------------------------------------------------------

export function adjustShelterNeed(
  state: GameState,
  shelterId: string,
  item: "blankets" | "jackets",
  delta: number,
): GameState {
  return {
    ...state,
    shelters: state.shelters.map((shelter) => {
      if (shelter.id !== shelterId) return shelter;
      if (item === "blankets") {
        const next = Math.max(0, Math.min(shelter.blanketsTotal, shelter.blanketsNeeded + delta));
        return { ...shelter, blanketsNeeded: next };
      }
      const next = Math.max(0, Math.min(shelter.jacketsTotal, shelter.jacketsNeeded + delta));
      return { ...shelter, jacketsNeeded: next };
    }),
  };
}

export function toggleShelterOpen(state: GameState, shelterId: string): GameState {
  return {
    ...state,
    shelters: state.shelters.map((shelter) =>
      shelter.id === shelterId ? { ...shelter, open: !shelter.open } : shelter,
    ),
  };
}

export function markExplored(state: GameState): GameState {
  return state.explored ? state : { ...state, explored: 1 };
}

// ---- Leaderboard ---------------------------------------------------------

/** Deliveries Alex had before this session. */
export const BASE_DELIVERIES = 21;
/** Blankets and jackets Alex had delivered before this session. */
export const BASE_PIECES = 80;

export function leaderboard(state: GameState): Player[] {
  const me: Player = {
    name: `${ME.name} (You)`,
    weekXp: state.weekXp,
    level: levelIndex(state.xp) + 1,
    title: levelName(state.xp),
    deliveries: BASE_DELIVERIES + state.runs,
    isMe: true,
  };
  return [...OTHER_PLAYERS, me].sort((a, b) => b.weekXp - a.weekXp);
}
