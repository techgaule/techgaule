import type { Metadata } from "next";
import type { ReactNode } from "react";
import "./globals.css";

export const metadata: Metadata = {
  metadataBase: new URL("https://techgaule.tech"),
  title: "TechGaule — Learn. Practice. Think Like a Defender.",
  description:
    "Build practical cybersecurity skills with guided learning, hands-on labs, and CTF challenges from Nepal's cybersecurity learning community.",
  icons: {
    icon: [
      { url: "/assets/brand/favicon-32.png", sizes: "32x32", type: "image/png" },
      { url: "/assets/brand/icon-192.png", sizes: "192x192", type: "image/png" },
    ],
    apple: "/assets/brand/apple-touch-icon.png",
  },
  openGraph: {
    type: "website",
    title: "TechGaule — Gaule ko Soch, Hacker ko Approach",
    images: [{ url: "/assets/og-banner.jpg", width: 1200, height: 630 }],
  },
  twitter: {
    card: "summary_large_image",
    images: [{ url: "/assets/og-banner.jpg" }],
  },
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en">
      <head>
        <link rel="manifest" href="/site.webmanifest?v=2" />
      </head>
      <body>{children}</body>
    </html>
  );
}
