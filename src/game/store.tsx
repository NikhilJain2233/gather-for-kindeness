/**
 * Shared app state for every page.
 *
 * Right now the data lives in the browser's memory and resets on reload.
 * To connect a backend: load the state here, and replace the body of each
 * action below with an API call. Pages only use `useGame()`, so they won't change.
 */
import {
  createContext,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";
import { toast } from "sonner";

import * as rules from "./logic";
import { createInitialState } from "./seed";
import type { ChannelId, GameState, Result } from "./types";

interface GameActions {
  claim: (donationId: number) => ReturnType<typeof rules.claimDonation>;
  rivalTakes: (donationId: number) => void;
  verifyPickup: (code: string) => ReturnType<typeof rules.verifyPickup>;
  arrive: () => void;
  acceptReroute: (shelterId: string) => ReturnType<typeof rules.acceptReroute>;
  setRerouteDismissed: (dismissed: boolean) => void;
  verifyDelivery: (code: string, hasPhoto: boolean) => ReturnType<typeof rules.verifyDelivery>;
  release: () => void;
  closeMission: () => void;
  post: (channel: ChannelId, text: string) => ReturnType<typeof rules.postMessage>;
  registerDonation: (items: {
    blankets: number;
    jackets: number;
  }) => ReturnType<typeof rules.registerDonation>;
  adjustShelterNeed: (shelterId: string, item: "blankets" | "jackets", delta: number) => void;
  toggleShelterOpen: (shelterId: string) => void;
  markExplored: () => void;
}

interface GameContextValue {
  state: GameState;
  actions: GameActions;
}

const GameContext = createContext<GameContextValue | null>(null);

export function GameProvider({ children }: { children: ReactNode }) {
  const [state, setState] = useState<GameState>(createInitialState);
  // Always holds the newest state so an action can answer straight away.
  const latest = useRef(state);

  const actions = useMemo<GameActions>(() => {
    const commit = (next: GameState) => {
      latest.current = next;
      setState(next);
    };
    const run = <R extends string>(result: Result<R>) => {
      commit(result.state);
      return result;
    };
    return {
      claim: (donationId) => run(rules.claimDonation(latest.current, donationId, Date.now())),
      rivalTakes: (donationId) => commit(rules.markTakenByRival(latest.current, donationId)),
      verifyPickup: (code) => run(rules.verifyPickup(latest.current, code)),
      arrive: () => commit(rules.arriveAtShelter(latest.current)),
      acceptReroute: (shelterId) => run(rules.acceptReroute(latest.current, shelterId)),
      setRerouteDismissed: (dismissed) =>
        commit(rules.setRerouteDismissed(latest.current, dismissed)),
      verifyDelivery: (code, hasPhoto) => run(rules.verifyDelivery(latest.current, code, hasPhoto)),
      release: () => commit(rules.releaseMission(latest.current)),
      closeMission: () => commit(rules.closeMission(latest.current)),
      post: (channel, text) => run(rules.postMessage(latest.current, channel, text)),
      registerDonation: (items) =>
        run(
          rules.registerDonation(latest.current, items, {
            x: 80 + Math.random() * 180,
            y: 60 + Math.random() * 130,
            code: String(Math.floor(100000 + Math.random() * 900000)),
          }),
        ),
      adjustShelterNeed: (shelterId, item, delta) =>
        commit(rules.adjustShelterNeed(latest.current, shelterId, item, delta)),
      toggleShelterOpen: (shelterId) => commit(rules.toggleShelterOpen(latest.current, shelterId)),
      markExplored: () => commit(rules.markExplored(latest.current)),
    };
  }, []);

  // A claimed pickup is held for 45 minutes, then opens up for others again.
  const leaseEndsAt =
    state.run && (state.run.step === "pickup" || state.run.step === "en-route")
      ? state.run.leaseEndsAt
      : null;
  useEffect(() => {
    if (leaseEndsAt === null) return;
    const timer = window.setTimeout(
      () => {
        actions.release();
        toast("Your lease ended. The mission is open again.");
      },
      Math.max(0, leaseEndsAt - Date.now()),
    );
    return () => window.clearTimeout(timer);
  }, [leaseEndsAt, actions]);

  const value = useMemo(() => ({ state, actions }), [state, actions]);
  return <GameContext.Provider value={value}>{children}</GameContext.Provider>;
}

export function useGame(): GameContextValue {
  const value = useContext(GameContext);
  if (!value) throw new Error("useGame must be used inside <GameProvider>");
  return value;
}
