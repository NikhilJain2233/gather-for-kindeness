import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Blanket Run",
  description: "Donation pickup and delivery coordination",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
