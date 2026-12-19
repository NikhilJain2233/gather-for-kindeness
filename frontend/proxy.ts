import { NextResponse, type NextRequest } from "next/server";

export function proxy(request: NextRequest) {
  const path = request.nextUrl.pathname;
  const legacy = new Set([
    "/leaderboard",
    "/mission-victory",
    "/gamified-locality-map",
  ]);
  if (legacy.has(path)) {
    return NextResponse.redirect(new URL("/dashboard", request.url));
  }
  if (path === "/pickup-verification") {
    return NextResponse.redirect(new URL("/scan", request.url));
  }
  if (path === "/mid-route-update") {
    return NextResponse.redirect(new URL("/mid-route", request.url));
  }
  return NextResponse.next();
}
