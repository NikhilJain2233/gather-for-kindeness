This is a [Next.js](https://nextjs.org) project bootstrapped with [`create-next-app`](https://nextjs.org/docs/app/api-reference/cli/create-next-app).

## Getting Started

First, run the development server:

```bash
npm run dev
# or
yarn dev
# or
pnpm dev
# or
bun dev
```

Open [http://localhost:3000](http://localhost:3000) with your browser to see the result.

You can start editing the page by modifying `app/page.tsx`. The page auto-updates as you edit the file.

This project uses [`next/font`](https://nextjs.org/docs/app/building-your-application/optimizing/fonts) to automatically optimize and load [Geist](https://vercel.com/font), a new font family for Vercel.

## Explore map and location privacy

The Explore page uses Leaflet with OpenStreetMap tiles and plots only open shelter needs that include published coordinates. It does not expose donation pickup coordinates.

The map asks for device location only after you select **Locate me**. That one-time position stays in page memory, is not sent to the app backend, and can be cleared from the map. OpenStreetMap tile requests reveal the map area being viewed to its tile servers.

The Nearby pickup requests page also requests location only after you start a search. It sends the coordinates once to find nearby offers; it does not add them to your user profile.

## Mid-route tracking and alerts

The Mid-route page displays the assigned volunteer’s pickup, current destination, and any suggested or previous destination using saved coordinates. Route coordinates are served only to the assigned volunteer. The map does not track a device continuously or provide turn-by-turn directions.

While a signed-in user has the app open, the shell checks their assigned runs every 15 seconds and shows an in-app alert when a reroute is needed or the destination changes. This is not a browser or mobile push notification and won’t appear while the app is closed.

## Learn More

To learn more about Next.js, take a look at the following resources:

- [Next.js Documentation](https://nextjs.org/docs) - learn about Next.js features and API.
- [Learn Next.js](https://nextjs.org/learn) - an interactive Next.js tutorial.

You can check out [the Next.js GitHub repository](https://github.com/vercel/next.js) - your feedback and contributions are welcome!

## Deploy on Vercel

The easiest way to deploy your Next.js app is to use the [Vercel Platform](https://vercel.com/new?utm_medium=default-template&filter=next.js&utm_source=create-next-app&utm_campaign=create-next-app-readme) from the creators of Next.js.

Check out our [Next.js deployment documentation](https://nextjs.org/docs/app/building-your-application/deploying) for more details.
