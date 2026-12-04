import type { Metadata } from "next";
import type { ReactNode } from "react";
import "./globals.css";

export const metadata: Metadata = {
  metadataBase: new URL("https://techgaule.tech"),
  title: "TechGaule — Learn. Practice. Think Like a Defender.",
  description:
    "Build practical cybersecurity skills with guided learning, hands-on labs, and CTF challenges from Nepal's cybersecurity learning community.",
  icons: {
    icon: "/favicon.ico",
    apple: "/apple-touch-icon.png?v=2",
  },
  openGraph: {
    type: "website",
    url: "https://techgaule.tech",
    title: "TechGaule — Nepal Cybersecurity Community",
    images: [{ url: "/og-banner.jpg", width: 1200, height: 630 }],
  },
  twitter: {
    card: "summary_large_image",
    images: [{ url: "/og-banner.jpg" }],
  },
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en">
      <head>
        <link rel="icon" href="/favicon.ico" sizes="32x32" />
        <link rel="manifest" href="/site.webmanifest?v=2" />
      </head>
      <body>{children}</body>
    </html>
  );
}
