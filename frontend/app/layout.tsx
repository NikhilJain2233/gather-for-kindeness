import type { Metadata } from "next";
import { DM_Sans, Space_Grotesk } from "next/font/google";
import "./globals.css";

const dmSans = DM_Sans({
  subsets: ["latin"],
  variable: "--font-dm-sans",
  weight: ["400", "500", "600", "700"],
});

const spaceGrotesk = Space_Grotesk({
  subsets: ["latin"],
  variable: "--font-space-grotesk",
  weight: ["400", "500", "600", "700"],
});

export const metadata: Metadata = {
  metadataBase: new URL("https://gather.amplify.app"),
  applicationName: "Zaria",
  title: {
    default: "Zaria | Winter Relief Dispatch",
    template: "%s | Zaria",
  },
  description:
    "Weather-aware winter relief dispatch, atomic DynamoDB allocation, QR chain-of-custody, and dark road-routed live tracking across Indian night shelters.",
  openGraph: {
    type: "website",
    siteName: "Zaria",
    title: "Zaria | Winter Relief Dispatch",
    description:
      "Coordinate winter relief donations, cold-wave shelter triage, mid-route rerouting, and live road-routed deliveries on AWS serverless infrastructure.",
    url: "https://gather.amplify.app",
  },
  twitter: {
    card: "summary",
    title: "Zaria | Winter Relief Dispatch",
    description:
      "Weather-aware winter relief dispatch and live corridor tracking built on AWS.",
  },
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en" className={`${dmSans.variable} ${spaceGrotesk.variable}`}>
      <body>{children}</body>
    </html>
  );
}
