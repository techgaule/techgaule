import type { Metadata } from "next";
import type { ReactNode } from "react";
import "./globals.css";

export const metadata: Metadata = {
  title: "TechGaule — Learn. Practice. Think Like a Defender.",
  description:
    "Build practical cybersecurity skills with guided learning, hands-on labs, and CTF challenges from Nepal's cybersecurity learning community.",
  icons: {
    icon: "/assets/favicon.jpg",
  },
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
