import Link from "next/link";
import { MapPin } from "lucide-react";
import BrandLogo from "@/components/layout/BrandLogo";

const quickLinks = [
  { label: "Home", href: "#home" },
  { label: "About TechGaule", href: "#about" },
  { label: "Community", href: "#community" },
  { label: "Get started", href: "#get-started" },
];

const learningLinks = [
  { label: "Learning paths", href: "/learn" },
  { label: "Hands-on labs", href: "/challenges" },
  { label: "CTF practice", href: "/ctf" },
  { label: "Challenge categories", href: "/challenges" },
];

const communityLinks = [
  { label: "Our community", href: "#community" },
  { label: "Contribute a challenge", href: "#community" },
  { label: "Learning principles", href: "#community" },
];

function FooterColumn({
  title,
  links,
}: {
  title: string;
  links: { label: string; href: string }[];
}) {
  return (
    <div className="footer-column">
      <h3>{title}</h3>
      <ul className="footer-links">
        {links.map((link) => (
          <li key={link.label}>
            <Link href={link.href}>{link.label}</Link>
          </li>
        ))}
      </ul>
    </div>
  );
}

export default function Footer() {
  return (
    <footer className="site-footer" id="about">
      <div className="container">
        <div className="footer-main">
          <div className="footer-brand">
            <Link href="#home" aria-label="TechGaule home" className="wordmark">
              <BrandLogo className="brand-logo-footer" />
            </Link>
            <p>
              Practical cybersecurity learning, hands-on labs, and CTF practice
              for curious minds.
            </p>
            <span className="footer-slogan">
              Don&apos;t judge the Gaule. Judge the effort.
            </span>
          </div>

          <FooterColumn title="Explore" links={quickLinks} />
          <FooterColumn title="Learning" links={learningLinks} />
          <FooterColumn title="Community" links={communityLinks} />
        </div>

        <div className="footer-bottom">
          <p>© TechGaule. All rights reserved. Learn with curiosity.</p>
          <nav className="footer-legal-links" aria-label="Legal information">
            <Link href="/ethics">Rules of Engagement &amp; Ethics</Link>
            <Link href="/terms">Terms of Service</Link>
            <Link href="/privacy">Privacy Policy</Link>
          </nav>
          <p className="footer-location">
            <MapPin aria-hidden="true" />
            Nepal, open to the world
          </p>
        </div>
      </div>
    </footer>
  );
}
