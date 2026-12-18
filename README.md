# Blanket Run

Blanket Run is a community app where donors and volunteers move blankets and jackets from homes to shelters, completing missions and earning XP and rewards for every delivery.

This repository is the frontend only. Game rules, demo data and state are kept in `src/game/` so a backend can be connected later by changing the store alone.

## Tech stack

- [TanStack Start](https://tanstack.com/start) (React 19, file-based routing)
- Vite, Tailwind CSS v4, shadcn/ui (Radix)
- Vitest and Testing Library

## Getting started

You need [Bun](https://bun.sh) (or Node.js 20+ with npm).

```sh
bun install
bun run dev
```

The dev server runs on http://localhost:8080.

## Scripts

| Command            | What it does              |
| ------------------ | ------------------------- |
| `bun run dev`      | Start the dev server      |
| `bun run build`    | Production build          |
| `bun run preview`  | Preview the build         |
| `bun run test`     | Run the tests once        |
| `bun run lint`     | Lint the project          |
| `bun run format`   | Format with Prettier      |

## Project layout

- `src/routes/`: one page per file (home, dashboard, map, mission, community, leaderboard, achievements, donate, shelters)
- `src/game/`: pure game rules (`logic.ts`), demo data (`seed.ts`) and state (`store.tsx`)
- `src/components/blanket/`: app-specific components
- `src/components/ui/`: shared UI primitives
- `src/styles.css`: colour, font and shadow tokens

## Data and backend

This frontend stores nothing about the user: no cookies, local storage or network calls. All state lives in memory in `src/game/store.tsx` and resets on reload, and the demo data comes from `src/game/seed.ts`. When the backend is ready, load the state and replace each action in the store with an API call; the pages only use `useGame()`, so they do not need to change. Real sign-in replaces the demo form in `src/routes/index.tsx`.
