"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { Menu, X } from "lucide-react";
import ButtonLink from "@/components/ui/ButtonLink";
import BrandLogo from "@/components/layout/BrandLogo";
import { apiRequest } from "@/shared/api/client";

const navigation = [
  { label: "Home", href: "/#home" },
  { label: "Learn", href: "/learn" },
  { label: "Labs", href: "/challenges" },
  { label: "CTF Practice", href: "/ctf" },
  { label: "Challenges", href: "/challenges" },
  { label: "Community", href: "/#community" },
  { label: "About", href: "/#about" },
];

export default function Navbar() {
  const router = useRouter();
  const [menuOpen, setMenuOpen] = useState(false);
  const [signedIn, setSignedIn] = useState(false);
  const [sessionChecked, setSessionChecked] = useState(false);
  const [signingOut, setSigningOut] = useState(false);
  const [signOutError, setSignOutError] = useState("");

  useEffect(() => {
    let active = true;
    apiRequest("/auth/me")
      .then(() => active && setSignedIn(true))
      .catch(() => active && setSignedIn(false))
      .finally(() => active && setSessionChecked(true));
    return () => {
      active = false;
    };
  }, []);

  function closeMenu() {
    setMenuOpen(false);
  }

  async function signOut() {
    setSigningOut(true);
    setSignOutError("");
    try {
      const response = await fetch("/api/logout", { method: "POST", credentials: "same-origin", cache: "no-store" });
      if (!response.ok) throw new Error("Sign out failed.");
      setSignedIn(false);
      closeMenu();
      router.replace("/");
      router.refresh();
    } catch {
      setSignOutError("Could not sign out. Please try again.");
    } finally {
      setSigningOut(false);
    }
  }

  function accountActions() {
    if (!sessionChecked) return null;
    return signedIn ? (
      <>
        <Link className="nav-sign-in" href="/dashboard" onClick={closeMenu}>Dashboard</Link>
        <button className="nav-sign-in nav-sign-out" type="button" onClick={() => void signOut()} disabled={signingOut}>
          {signingOut ? "Signing out…" : "Sign out"}
        </button>
      </>
    ) : (
      <>
        <Link className="nav-sign-in" href="/login" onClick={closeMenu}>Sign In</Link>
        <ButtonLink href="/register" className="nav-get-started" onClick={closeMenu}>Get Started</ButtonLink>
      </>
    );
  }

  return (
    <header className="site-header">
      <div className="container">
        <div className="nav-shell">
          <Link
            href="/#home"
            aria-label="TechGaule home"
            className="wordmark"
            onClick={closeMenu}
          >
            <BrandLogo placement="header" isDark={false} />
          </Link>

          <nav className="desktop-nav" aria-label="Main navigation">
            {navigation.map((item, index) => (
              <Link
                key={item.href}
                className="nav-link"
                href={item.href}
                aria-current={index === 0 ? "page" : undefined}
              >
                {item.label}
              </Link>
            ))}
          </nav>

          <div className="nav-actions">
            {accountActions()}
          </div>
          {signOutError ? <p className="auth-alert auth-alert-error nav-sign-out-error" role="alert">{signOutError}</p> : null}

          <button
            className="menu-toggle"
            type="button"
            aria-label={menuOpen ? "Close navigation menu" : "Open navigation menu"}
            aria-expanded={menuOpen}
            aria-controls="mobile-navigation"
            onClick={() => setMenuOpen((open) => !open)}
          >
            {menuOpen ? <X aria-hidden="true" /> : <Menu aria-hidden="true" />}
          </button>
        </div>

        <nav
          id="mobile-navigation"
          className="mobile-nav"
          data-open={menuOpen}
          aria-label="Mobile navigation"
          hidden={!menuOpen}
        >
          {navigation.map((item, index) => (
            <Link
              key={item.href}
              href={item.href}
              aria-current={index === 0 ? "page" : undefined}
              onClick={closeMenu}
            >
              {item.label}
            </Link>
          ))}
          <div className="mobile-nav-actions">
            {accountActions()}
          </div>
          {signOutError ? <p className="auth-alert auth-alert-error nav-sign-out-error" role="alert">{signOutError}</p> : null}
        </nav>
      </div>
    </header>
  );
}
