import "./globals.css";
import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "DinkZone",
  description: "Pickleball court discovery and booking with DZ Credits",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}

