"use client";

import { useState } from "react";
import Link from "next/link";
import { Menu, X } from "lucide-react";
import ButtonLink from "@/components/ui/ButtonLink";
import BrandLogo from "@/components/layout/BrandLogo";

const navigation = [
  { label: "Home", href: "#home" },
  { label: "Learn", href: "#learn" },
  { label: "Labs", href: "#labs" },
  { label: "CTF Practice", href: "#challenges" },
  { label: "Community", href: "#community" },
  { label: "About", href: "#about" },
];

export default function Navbar() {
  const [menuOpen, setMenuOpen] = useState(false);

  function closeMenu() {
    setMenuOpen(false);
  }

  return (
    <header className="site-header">
      <div className="container">
        <div className="nav-shell">
          <Link
            href="#home"
            aria-label="TechGaule home"
            className="wordmark"
            onClick={closeMenu}
          >
            <BrandLogo placement="header" />
          </Link>

          <nav className="desktop-nav" aria-label="Main navigation">
            {navigation.map((item, index) => (
              <a
                key={item.href}
                className="nav-link"
                href={item.href}
                aria-current={index === 0 ? "page" : undefined}
              >
                {item.label}
              </a>
            ))}
          </nav>

          <div className="nav-actions">
            <a className="nav-sign-in" href="#get-started">
              Sign In
            </a>
            <ButtonLink href="#get-started" className="nav-get-started">
              Get Started
            </ButtonLink>
          </div>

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
            <a
              key={item.href}
              href={item.href}
              aria-current={index === 0 ? "page" : undefined}
              onClick={closeMenu}
            >
              {item.label}
            </a>
          ))}
          <div className="mobile-nav-actions">
            <a className="nav-sign-in" href="#get-started" onClick={closeMenu}>
              Sign In
            </a>
            <ButtonLink
              href="#get-started"
              className="nav-get-started"
              onClick={closeMenu}
            >
              Get Started
            </ButtonLink>
          </div>
        </nav>
      </div>
    </header>
  );
}
