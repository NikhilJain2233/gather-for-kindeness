## Blanket Run project rules

- Frontend only: no server functions, database or real sign-in in this repo. Why: a separate team builds the backend.
- One page per file in `src/routes/` (`index` for the public home page with the log-in form, `dashboard`, `map`, `mission`, `community`, `leaderboard`, `achievements`, `donate`, `shelters`); each signed-in page wraps its content in `<AppShell>` from `src/components/blanket/`. Why: pages must be easy to change one at a time.
- All business rules (XP, levels, codes, shelter matching, rerouting) are pure functions in `src/game/logic.ts`, covered by `src/test/game-logic.test.ts`; pages never compute rewards themselves. Why: the backend team can port the rules unchanged.
- Pages read and change data only through `useGame()` in `src/game/store.tsx`; demo data lives in `src/game/seed.ts`. Why: connecting an API later touches the store only.
- Colours, gradients, shadows and fonts are tokens in `src/styles.css`; shared visual pieces are in `src/components/blanket/ui.tsx`. Why: the palette can be retuned in one place.
