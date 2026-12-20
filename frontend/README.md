# Zaria Frontend (Winter Relief Dispatch)

Next.js 16 (App Router, Turbopack) web interface for **Zaria**, deployed on AWS Amplify Gen 3 at `https://gather.amplify.app` (`ap-south-1`).

## Key Routes

| Route | Purpose |
| --- | --- |
| `/` | Landing page with direct entry to live relief map and dispatch board |
| `/live-tracking` | Dark command cockpit with Esri Dark Gray Canvas + OSRM road-routed corridors (public preview & opted-in live campaign GPS mode) |
| `/dispatch` | Cold-wave scored match board and run claiming |
| `/explore` | Open shelter needs map with optional one-time location lookup |
| `/shelters` | Shelter triage and cold-wave severity dashboard |
| `/donor`, `/donor/new` | Donor listing and inventory management |
| `/volunteer` | Nearby geohashed pickup offers |
| `/mid-route` | Mid-route surplus flagging and alternate shelter rerouting |
| `/scan` | QR parcel handoff scanner (`html5-qrcode` + `qrcode.react`) |
| `/mission-complete` | Completed runs and delivery verification summary |
| `/login`, `/register`, `/auth/callback` | Cognito email/password and Google SSO flows |

## Local Development

```powershell
npm install
npm run dev
```

Required environment variables (`.env.local` locally, Amplify environment variables in deployed environments):

- `API_URL` — Backend API base URL (server-side proxy target)
- `NEXT_PUBLIC_API_URL` — Backend API base URL (client-side fetch fallback)
- `NEXT_PUBLIC_COGNITO_CLIENT_ID` — Cognito App Client ID
- `NEXT_PUBLIC_COGNITO_DOMAIN` — Cognito Hosted UI domain

## Quality Checks

```powershell
npm run lint
npx tsc --noEmit
npm run build
```

## Deploy (AWS Amplify Gen 3)

```powershell
aws amplifygen3 deploy --app gather -e preview --region ap-south-1
aws amplifygen3 deploy --app gather -e production --region ap-south-1
```

## Brand Assets

Figma-authored SVG assets (`Horizon Split Z` mark) live in `public/brand/` and `app/icon.svg`.

## Privacy Notes

- **`/live-tracking`**: Public corridor overview shows only hub-to-shelter road routes with zero personal GPS data. Live campaign GPS sharing is strictly opt-in, stops immediately when toggled off, and expires automatically on the backend after 120 seconds.
- **`/explore`**: Plots only open shelter needs with published coordinates. One-time **Locate me** coordinates stay in browser memory.
- **`/volunteer`**: Requests device location only when searching for nearby pickup offers and does not save coordinates to your profile.
