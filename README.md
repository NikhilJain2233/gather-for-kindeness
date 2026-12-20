<p align="center">
  <img src="frontend/public/brand/zaria-lockup-dark.svg" alt="Zaria — Winter Relief Dispatch" width="320" />
</p>

<h3 align="center">Weather-aware winter relief dispatch, atomic allocation, and live corridor tracking on AWS serverless infrastructure.</h3>

<p align="center">
  <a href="https://gather.amplify.app"><strong>Live Production App</strong></a>
  &nbsp;|&nbsp;
  <a href="https://gather.amplify.app/live-tracking"><strong>Live Tracking Cockpit</strong></a>
  &nbsp;|&nbsp;
  <a href="https://gather.amplify.app/dispatch"><strong>Dispatch Board</strong></a>
  &nbsp;|&nbsp;
  <a href="https://gather.amplify.app/explore"><strong>Relief Map</strong></a>
</p>

---

## What Zaria Solves

Every winter in North India, blankets, quilts, and thermal wear sit unallocated in donor closets and collection hubs while night shelters (`Rain Baseras`) hit sub-5°C lows and overflow unevenly. Ad-hoc WhatsApp coordination creates three failure modes:

1. **Wrong-priority delivery**: Supplies go to convenient shelters instead of the coldest, highest-urgency shelters.
2. **Double-claiming & race conditions**: Multiple volunteers claim the same donation lot or over-deliver to a shelter that is already covered.
3. **Zero mid-route adaptability or accountability**: When a shelter fills up mid-drive, surplus blankets go wasted and donors have no proof of handoff.

**Zaria** turns fragmented winter drives into a coordinated, weather-prioritized logistics network built entirely on AWS.

## Live Deployments (`ap-south-1`)

| Surface | URL | Details |
| --- | --- | --- |
| Production Frontend | `https://gather.amplify.app` | Next.js 16 (Turbopack) on AWS Amplify Gen 3 |
| Preview Frontend | `https://preview-vgkh--gather.amplify.app` | Staging/preview Amplify environment |
| Serverless Backend API | `https://djdvmud3pd.execute-api.ap-south-1.amazonaws.com` | FastAPI + Mangum on AWS Lambda + HTTP API v2 |
| Health Endpoint | `https://djdvmud3pd.execute-api.ap-south-1.amazonaws.com/api/v1/health` | Returns live API status & version |
| Auth (Cognito + Google SSO) | Hosted UI in `ap-south-1` | Email/password & Google OAuth 2.0 federated sign-in |

## Key Capabilities

- **Live Cold-Wave Weather Triage**: Scheduled EventBridge Lambda (`weather-sync`) polls Open-Meteo `daily.temperature_2m_min` (with current-temp fallback and coordinate deduplication) to score shelters as `CRITICAL`, `HIGH`, or `NORMAL`, updating match priority scores and publishing `COLD_WAVE_ALERT` events to SQS/SNS.
- **Atomic Double-Claim Protection**: Donation claims, parcel handoffs, and shelter allocations execute via DynamoDB `TransactWriteItems` with optimistic version checks so two volunteers can never claim the same inventory simultaneously.
- **Dark Road-Routed Live Tracking (`/live-tracking`)**:
  - Built on Esri ArcGIS `World_Dark_Gray_Base` + `World_Dark_Gray_Reference` (zero API key, zero watermark, dark OSM fallback) with cached OSRM driving-route geometry (`router.project-osrm.org`).
  - **Dual-mode privacy architecture**: Authenticated volunteers with an active run see **Live Campaign Mode** (opted-in GPS sharing with 120s TTL, teammate tracking, and amber dashed reroute arcs). Unauthenticated judges and guests see **Public Corridor Overview Mode** (real scored hub-to-shelter road routes with zero personal GPS exposed).
- **Mid-Route Surplus Rerouting (`/mid-route`)**: Volunteers or coordinators can flag surplus inventory in transit, compute alternate shelters in real time, and review reroute suggestions without restarting the mission.
- **QR Chain-of-Custody & S3 Delivery Proofs (`/scan`, `/mission-complete`)**: Generate/scan parcel QR tokens to verify pickup and shelter drop-off, paired with presigned Amazon S3 proof uploads.
- **Role-Based Workspaces & Google SSO**: Supports donors (`/donor`, `/donor/new`), volunteers (`/volunteer`, `/dispatch`, `/live-tracking`), and shelter/org admins (`/shelters`) backed by server-verified Cognito RS256 JWKS tokens and organization-scoped RBAC.

## Architecture

```mermaid
flowchart LR
    U["Browser / Mobile (Donor, Volunteer, Judge)"] --> AMP["AWS Amplify Gen 3<br/>Next.js 16 (Zaria)"]
    AMP -->|HTTPS + Bearer JWT| APIGW["Amazon API Gateway<br/>HTTP API v2"]
    APIGW --> API["AWS Lambda<br/>FastAPI + Mangum"]

    AMP -->|OAuth 2.0 / PKCE| COG["Amazon Cognito<br/>User Pool + Google SSO"]
    COG -.->|JWKS RS256 verify| API

    API -->|TransactWriteItems| DDB["Amazon DynamoDB<br/>Users, Orgs, Donations,<br/>Needs, Runs, Parcels"]
    API -->|Presigned URLs| S3["Amazon S3<br/>Delivery Proofs"]
    API -->|Async events| SQS["Amazon SQS + DLQ"]
    SQS --> WORKER["Notifications Worker Lambda"]
    WORKER --> SNS["Amazon SNS<br/>Cold-Wave & Reroute Alerts"]

    EB["EventBridge Schedule"] --> WSYNC["Weather Sync Lambda"]
    WSYNC -->|Fetch min temp| OM["Open-Meteo API"]
    WSYNC --> DDB
    WSYNC --> SQS

    AMP -->|Road geometry| OSRM["OSRM Routing API"]
    AMP -->|Dark basemap tiles| ESRI["Esri Dark Gray Canvas"]
```

## Live Seeded Dataset (Public Hubs & Municipal Shelters)

To make the live deployment immediately meaningful for testing and judging, `scripts/seed_live_data.py` populates DynamoDB idempotently (deterministic UUIDv5 IDs) using **real public collection hubs and municipal/NGO night shelters**, paired with clearly labeled **demo donation lots and inventory allocations**:

- **10 real Goonj collection hubs** + **4 labeled pilot hubs** (Connaught Place, Chandigarh, Shimla, Lucknow)
- **19 real public municipal/NGO night shelters** (Delhi DUSIB/SPYM, Shimla MCS, Chandigarh MCC, Dehradun, Gurugram MCG, Noida Authority, Lucknow LMC, Agra Nagar Nigam, Patna PMC, Jaipur JMC, Chennai GCC)
- **Live Open-Meteo severity breakdown** (last verified run): `2 CRITICAL` (Shimla `3.0°C`, Chandigarh `6.3°C`), `14 HIGH`, `3 NORMAL`
- **Active demo workflows**: multi-volunteer Delhi Gate campaign, a `REROUTE_NEEDED` run at Kudsia Ghat (ISBT), geohashed nearby pickup offers, and scored cross-city dispatch matches

> Note: Shelter locations and hub addresses are sourced from public directories; donation quantities, campaign runs, and volunteer records are labeled demo allocations created for Winter Hacks evaluation.

## 3-Minute Judge Demo Flow

1. **Landing (`https://gather.amplify.app`)**: Branded Zaria overview with direct actions to the map and dispatch board.
2. **Live Tracking Cockpit (`https://gather.amplify.app/live-tracking`)**:
   - Inspect **Shimla (`Khalini Rain Basera - Shimla`)** — glowing lime OSRM switchback route (`5.7 km`, `13 min`, `CRITICAL · 3.0°C`).
   - Switch to **East Delhi (`Anand Vihar ISBT Night Shelter`)** — road-aligned city corridor (`5 km`, `8 min`, `HIGH · 9.7°C`).
   - Click **Fit all** to view all 5 active corridor cities across North India; filter by **Critical**.
   - Click **Open in Google Maps** or **Claim on dispatch board** to jump straight into turn-by-turn or dispatch workflows.
3. **Dispatch Board (`https://gather.amplify.app/dispatch`)**: Browse weather-ranked matches and see match reason tags (`COLD WAVE`, `SAME CITY`, `CATEGORY MATCH`, distance).
4. **Explore Map & Shelter Triage (`https://gather.amplify.app/explore`, `/shelters`)**: Inspect open shelter needs and severity classifications.
5. **Sign In with Google (`https://gather.amplify.app/login`)**: Federated Cognito Google SSO creates/syncs your profile automatically; active campaign runs unlock live GPS sharing and `/mid-route` reroute controls.
6. **QR Custody & Donor Flow (`/scan`, `/donor`, `/donor/new`, `/mission-complete`)**: End-to-end donation listing, pickup/delivery QR verification, and proof flow.

## Technology Stack

- **Frontend**: Next.js 16.5 (App Router, Turbopack), React 19, TypeScript, Tailwind CSS v4, Leaflet, `html5-qrcode`, `qrcode.react`, `lucide-react`
- **Backend**: Python 3.12+, FastAPI, Mangum, Pydantic v2, boto3, PyJWT (RS256/JWKS)
- **AWS Services (`ap-south-1`)**: AWS Amplify Gen 3, AWS Lambda, Amazon API Gateway (HTTP API v2), Amazon Cognito (Email + Google SSO), Amazon DynamoDB (`TransactWriteItems`), Amazon S3 (presigned proofs), Amazon SQS + DLQ, Amazon SNS, Amazon EventBridge Schedule, Amazon CloudWatch, AWS IAM
- **External Open Data/Geo APIs**: Open-Meteo (cold-wave forecasts), OSRM (road-network driving geometry), Esri ArcGIS Dark Gray Canvas (basemap tiles with OSM fallback)
- **Infrastructure & Testing**: AWS SAM (`infrastructure/template.yaml`), Docker Compose, Pytest + Moto, ESLint, TypeScript (`tsc --noEmit`)

## Project Structure

```text
├── frontend/                  # Next.js 16 web app deployed on AWS Amplify Gen 3
│   ├── app/                   # App Router pages (/, /live-tracking, /dispatch, /explore, /shelters, /donor, /scan, /mid-route, /login, /register, /auth/callback)
│   │   └── components/        # AppShell, ZariaLogo, LiveTrackingMap, DispatchRouteMap, ExploreMap
│   ├── lib/                   # api.ts, dispatch.ts, routing.ts (OSRM client), auth helpers
│   └── public/brand/          # Figma-crafted Zaria SVG icon & lockup assets
├── app/                       # FastAPI serverless backend
│   ├── api/v1/routes/         # health, auth, users, organizations, dispatch, parcels
│   ├── core/                  # config, structured logging, exceptions, JWT verifier, RBAC
│   ├── db/                    # DynamoDB/AWS clients & serialization helpers
│   ├── repositories/          # Users, Organizations, Donations, Missions, Parcels, Dispatch
│   ├── schemas/               # Pydantic v2 request/response models
│   ├── services/              # Auth, User, Organization, Sprint2, Dispatch business logic
│   ├── workers/               # SQS notifications worker & EventBridge weather sync Lambda
│   ├── main.py                # FastAPI app factory
│   └── handler.py             # Mangum Lambda handler
├── infrastructure/
│   └── template.yaml          # AWS SAM infrastructure template
├── scripts/
│   ├── init_local_db.py       # Initializes local DynamoDB tables & GSIs
│   ├── seed_live_data.py      # Idempotent live DynamoDB seeder (Goonj hubs + shelters + Open-Meteo)
│   └── verify_live_dispatch.py
├── docker/                    # Local API + DynamoDB Local setup
├── docs/                      # Architecture, schema, auth, API, and workflow references
└── tests/                     # unit/, integration/, and infra/ Pytest + Moto suites
```

## Quick Start (Local)

### Backend

```powershell
# 1. Create and activate virtual environment
uv venv .venv
.\.venv\Scripts\Activate.ps1
uv pip install -r requirements-dev.txt

# 2. Configure local environment
Copy-Item .env.example .env

# 3. Run unit, integration, and infrastructure tests (Moto isolated AWS mocks)
pytest -v

# 4. Start FastAPI locally
uvicorn app.main:app --reload --port 8000
```

Swagger UI is available at `http://localhost:8000/docs` in `local` mode (disabled by default in `production`).

### Frontend

```powershell
cd frontend
npm install

# Create frontend/.env.local with:
# API_URL=https://djdvmud3pd.execute-api.ap-south-1.amazonaws.com
# NEXT_PUBLIC_API_URL=https://djdvmud3pd.execute-api.ap-south-1.amazonaws.com
# NEXT_PUBLIC_COGNITO_CLIENT_ID=<your-app-client-id>
# NEXT_PUBLIC_COGNITO_DOMAIN=<your-cognito-domain>

npm run dev
```

Verify frontend checks before deploying:

```powershell
npm run lint
npx tsc --noEmit
npm run build
```

## Deployment Notes

- **Backend resources** retain their original internal stack prefix (`blanket-run-dev-*` in `ap-south-1`, including Lambda functions, DynamoDB tables, Cognito pool, and S3 media bucket) to avoid breaking live state during the rebrand to **Zaria**.
- **Frontend deployment** runs via AWS Amplify Gen 3 (`gather` app, `production` and `preview` environments):

```powershell
cd frontend
aws amplifygen3 deploy --app gather -e production --region ap-south-1
```

## Security & Privacy

- **Zero exposed personal GPS**: Public corridor mode displays only hub-to-shelter routes. Live GPS sharing requires explicit volunteer opt-in on an active campaign run, expires after 120 seconds, and can be revoked immediately.
- **Server-side authorization**: All mutating API routes verify Cognito RS256 JWTs against JWKS and enforce organization/run RBAC; browser local storage holds no privileged secrets.
- **Protected media uploads**: Delivery proof photos upload via short-lived presigned S3 URLs restricted by bucket CORS rules.

## Documentation Index

- [Architecture & Request Lifecycle](docs/ARCHITECTURE.md)
- [DynamoDB Schema & Access Patterns](docs/DATABASE.md)
- [Authentication & RBAC](docs/AUTHENTICATION.md)
- [API Reference](docs/API.md)
- [Local Development & AWS Deployment](docs/LOCAL_DEVELOPMENT.md)
- [Winter Dispatch, Mid-Route Rerouting & S3 Proofs](docs/DISPATCH_WORKFLOW.md)
- [Frontend Notes](frontend/README.md)

---

Built for **Winter Hacks | Bharat Builds Tour | WeMakeDevs**.
