import Link from "next/link";
import type { ReactNode } from "react";
import BrandLogo from "@/components/layout/BrandLogo";

type AuthShellProps = {
  children: ReactNode;
  title: string;
  description: string;
  footer: ReactNode;
};

export default function AuthShell({
  children,
  title,
  description,
  footer,
}: AuthShellProps) {
  return (
    <main className="auth-page">
      <header className="auth-header container">
        <Link href="/" className="wordmark" aria-label="TechGaule homepage">
          <BrandLogo variant="stacked" className="brand-logo-auth" />
        </Link>
        <Link className="auth-home-link" href="/">
          Back to home
        </Link>
      </header>
      <div className="auth-content">
        <section className="auth-card" aria-labelledby="auth-title">
          <div className="auth-card-heading">
            <span className="eyebrow">
              <span className="eyebrow-mark" aria-hidden="true" />
              TechGaule account
            </span>
            <h1 id="auth-title">{title}</h1>
            <p>{description}</p>
          </div>
          {children}
          <div className="auth-card-footer">{footer}</div>
          <nav className="auth-legal-links" aria-label="Legal information">
            <Link href="/terms">Terms of Service</Link>
            <Link href="/privacy">Privacy Policy</Link>
          </nav>
        </section>
      </div>
    </main>
  );
}
