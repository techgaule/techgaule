"use client";

import { useState } from "react";
import type { ReactNode } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  BookOpen,
  Bell,
  ChevronDown,
  FlaskConical,
  LayoutDashboard,
  PanelLeftClose,
  PanelLeftOpen,
  Trophy,
  UserRound,
  UsersRound,
} from "lucide-react";
import BrandLogo from "@/components/layout/BrandLogo";
import PlatformSearch from "@/components/layout/PlatformSearch";

const navigation = [
  { label: "Dashboard", href: "/dashboard", icon: LayoutDashboard },
  { label: "Learning", href: "/learn", icon: BookOpen },
  { label: "Practice Labs", href: "/practice", icon: FlaskConical },
  { label: "CTF Arena", href: "/challenges", icon: Trophy },
  { label: "Community", href: "/organizations", icon: UsersRound },
  { label: "My Profile", href: "/profile", icon: UserRound },
];

function sectionTitle(pathname: string): string {
  if (pathname === "/dashboard") return "Dashboard";
  if (pathname.startsWith("/learn")) return "Learning";
  if (pathname.startsWith("/practice")) return "Practice Labs";
  if (pathname.startsWith("/challenges") || pathname.startsWith("/ctf")) return "CTF Arena";
  if (pathname.startsWith("/profile")) return "My Profile";
  if (pathname.startsWith("/challenge-management")) return "Challenge Studio";
  if (pathname.startsWith("/academy")) return "Academy Content";
  if (pathname.startsWith("/organizations")) return "Organizations";
  if (pathname.startsWith("/teams")) return "Teams";
  if (pathname.startsWith("/invitations")) return "Invitations";
  return "TechGaule";
}

export default function PlatformShell({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const [collapsed, setCollapsed] = useState(false);
  const [signingOut, setSigningOut] = useState(false);
  const [signOutError, setSignOutError] = useState("");
  const title = sectionTitle(pathname);

  async function signOut() {
    setSigningOut(true);
    setSignOutError("");
    try {
      const response = await fetch("/api/logout", {
        method: "POST",
        credentials: "same-origin",
        cache: "no-store",
      });
      if (!response.ok) throw new Error("Sign out failed.");
      router.replace("/login");
      router.refresh();
    } catch (reason) {
      setSignOutError(reason instanceof Error ? reason.message : "Could not sign out.");
    } finally {
      setSigningOut(false);
    }
  }

  return (
    <div className={`platform-shell${collapsed ? " platform-shell-collapsed" : ""}`}>
      <aside className="platform-sidebar" aria-label="Platform navigation">
        <Link className="platform-brand" href="/dashboard" aria-label="TechGaule dashboard">
          <BrandLogo variant="mark" alt="" className="platform-brand-mark" />
          <span>TechGaule</span>
        </Link>
        <nav className="platform-primary-nav" aria-label="Main sections">
          {navigation.map(({ label, href, icon: Icon }) => {
            const active = label === "CTF Arena"
              ? pathname.startsWith("/challenges") || pathname.startsWith("/ctf")
              : href === "/organizations"
                ? pathname.startsWith("/organizations") || pathname.startsWith("/teams") || pathname.startsWith("/invitations")
                : pathname === href || (href !== "/dashboard" && pathname.startsWith(`${href}/`));
            return (
              <Link
                key={label}
                href={href}
                className={active ? "platform-nav-link platform-nav-active" : "platform-nav-link"}
                aria-label={label}
                aria-current={active ? "page" : undefined}
                title={collapsed ? label : undefined}
              >
                <Icon aria-hidden="true" />
                <span>{label}</span>
              </Link>
            );
          })}
        </nav>
        <div className="platform-sidebar-footer">
          <Link href="/organizations">
            <UsersRound aria-hidden="true" />
            <span>Organizations</span>
          </Link>
        </div>
      </aside>

      <div className="platform-main">
        <header className="platform-topbar">
          <button
            className="platform-sidebar-toggle"
            type="button"
            aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
            aria-expanded={!collapsed}
            onClick={() => setCollapsed((value) => !value)}
          >
            {collapsed ? <PanelLeftOpen aria-hidden="true" /> : <PanelLeftClose aria-hidden="true" />}
          </button>
          <div className="platform-breadcrumb" aria-label="Breadcrumb">
            <span>TechGaule</span>
            <span aria-hidden="true">/</span>
            <strong>{title}</strong>
          </div>
          <PlatformSearch />
          <Link
            className="platform-notifications-link"
            href="/dashboard?section=notifications"
            aria-label="Notifications"
            title="Notifications"
          >
            <Bell aria-hidden="true" />
          </Link>
          <details className="platform-account-menu">
            <summary aria-label="Open profile and settings menu">
              <UserRound aria-hidden="true" />
              <span>Account</span>
              <ChevronDown aria-hidden="true" />
            </summary>
            <div className="platform-account-popover">
              <Link href="/profile">My Profile</Link>
              <Link href="/profile#account-security">Settings &amp; security</Link>
              <Link href="/invitations">Invitations</Link>
              <button type="button" onClick={() => void signOut()} disabled={signingOut}>
                {signingOut ? "Signing out…" : "Sign out"}
              </button>
              {signOutError ? <p role="alert">{signOutError}</p> : null}
            </div>
          </details>
        </header>
        <div className="platform-page-content">{children}</div>
      </div>
    </div>
  );
}
