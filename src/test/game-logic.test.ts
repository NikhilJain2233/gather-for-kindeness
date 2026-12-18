import { describe, expect, it } from "vitest";

import {
  acceptReroute,
  adjustShelterNeed,
  arriveAtShelter,
  claimDonation,
  levelIndex,
  nextThreshold,
  postMessage,
  registerDonation,
  toggleShelterOpen,
  verifyDelivery,
  verifyPickup,
} from "@/game/logic";
import { createInitialState } from "@/game/seed";
import type { GameState } from "@/game/types";

function must<R extends string>(
  result: { ok: true; state: GameState } | { ok: false; reason: R; state: GameState },
): GameState {
  if (!result.ok) throw new Error(`refused: ${result.reason}`);
  return result.state;
}

/** Claim Green Park (12 blankets, 6 jackets) and verify the pickup. Nearest shelter is Hope. */
function onTheWay(): GameState {
  const claimed = must(claimDonation(createInitialState(), 408, 0));
  return must(verifyPickup(claimed, "482913"));
}

describe("levels", () => {
  it("starts Alex at level 5 with 600 XP as the next goal", () => {
    expect(levelIndex(450) + 1).toBe(5);
    expect(nextThreshold(450)).toBe(600);
  });

  it("moves up a level exactly at the threshold", () => {
    expect(levelIndex(599) + 1).toBe(5);
    expect(levelIndex(600) + 1).toBe(6);
  });
});

describe("pickup", () => {
  it("refuses a wrong six-digit code", () => {
    const claimed = must(claimDonation(createInitialState(), 408, 0));
    const result = verifyPickup(claimed, "000000");
    expect(result.ok).toBe(false);
    expect(result.state.run?.step).toBe("pickup");
  });

  it("cannot be claimed twice", () => {
    const claimed = must(claimDonation(createInitialState(), 408, 0));
    const closed = { ...claimed, run: null };
    expect(claimDonation(closed, 408, 0)).toMatchObject({ ok: false, reason: "taken" });
  });
});

describe("delivery", () => {
  it("needs the coordinator code and a photo", () => {
    const atShelter = arriveAtShelter(onTheWay());
    expect(verifyDelivery(atShelter, "000000", true)).toMatchObject({ reason: "wrong-code" });
    expect(verifyDelivery(atShelter, "735204", false)).toMatchObject({ reason: "no-photo" });
  });

  it("pays 150 XP and 30 coins and lowers the shelter's need", () => {
    const done = must(verifyDelivery(arriveAtShelter(onTheWay()), "735204", true));
    expect(done.xp).toBe(600);
    expect(done.coins).toBe(150);
    expect(done.run?.leveledUp).toBe(true);
    const hope = done.shelters.find((s) => s.id === "hope");
    expect(hope?.blanketsNeeded).toBe(8);
    expect(hope?.jacketsNeeded).toBe(6);
  });

  it("sends the volunteer back to route options when the shelter closed meanwhile", () => {
    const atShelter = toggleShelterOpen(arriveAtShelter(onTheWay()), "hope");
    const result = verifyDelivery(atShelter, "735204", true);
    expect(result).toMatchObject({ ok: false, reason: "shelter-changed" });
    expect(result.state.run?.step).toBe("en-route");
    expect(result.state.xp).toBe(450);
  });

  it("adds 50 flexibility XP after accepting a new route", () => {
    const closed = toggleShelterOpen(onTheWay(), "hope");
    const rerouted = must(acceptReroute(closed, "city-rescue"));
    const done = must(verifyDelivery(arriveAtShelter(rerouted), "118462", true));
    expect(done.xp).toBe(450 + 200);
    expect(done.reroutes).toBe(1);
  });
});

describe("donating and community", () => {
  it("gives 20 XP and 5 coins for a registered donation, and refuses an empty one", () => {
    const start = createInitialState();
    const placement = { x: 100, y: 100, code: "123456" };
    expect(registerDonation(start, { blankets: 0, jackets: 0 }, placement).ok).toBe(false);
    const next = must(registerDonation(start, { blankets: 4, jackets: 2 }, placement));
    expect(next.xp).toBe(470);
    expect(next.coins).toBe(125);
  });

  it("gives 15 XP for the first community post only", () => {
    const first = must(postMessage(createInitialState(), "winter", "Hello"));
    const second = must(postMessage(first, "winter", "Again"));
    expect(first.xp).toBe(465);
    expect(second.xp).toBe(465);
  });

  it("keeps a shelter's need between zero and its total", () => {
    const start = createInitialState();
    expect(adjustShelterNeed(start, "hope", "blankets", 5).shelters[0]?.blanketsNeeded).toBe(20);
    expect(adjustShelterNeed(start, "hope", "jackets", -50).shelters[0]?.jacketsNeeded).toBe(0);
  });
});
