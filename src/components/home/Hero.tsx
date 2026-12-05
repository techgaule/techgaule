import {
  Activity,
  ArrowRight,
  Check,
  Code2,
  Globe,
  LockKeyhole,
  MapPin,
  Network,
  ShieldCheck,
} from "lucide-react";
import ButtonLink from "@/components/ui/ButtonLink";

export default function Hero() {
  return (
    <section className="hero">
      <div className="container hero-grid">
        <div className="hero-copy">
          <span className="hero-origin">
            <MapPin aria-hidden="true" />
            Born in Nepal. Built for curious minds everywhere.
          </span>
          <h1 className="hero-title">
            Learn. Practice.
            <br />
            Think Like a <span>Defender.</span>
          </h1>
          <p className="hero-tagline">Gaule ko Soch, Hacker ko Approach.</p>
          <p className="hero-description">
            Build real cybersecurity skills through guided learning, hands-on
            labs, and practical CTF challenges. Learn, experiment, and grow with
            the TechGaule community.
          </p>
          <div className="hero-actions">
            <ButtonLink href="#learn">
              Start Learning <ArrowRight aria-hidden="true" />
            </ButtonLink>
            <ButtonLink href="#challenges" variant="secondary">
              Explore Challenges
            </ButtonLink>
          </div>
          <div className="hero-note">
            <ShieldCheck aria-hidden="true" />
            Ethical practice. Practical skills. A stronger community.
          </div>
        </div>

        <div
          className="hero-visual"
          role="img"
          aria-label="Illustration of a simulated cybersecurity lab connecting a shield, network, and code"
        >
          <div className="visual-glow" aria-hidden="true" />
          <div className="visual-float float-left" aria-hidden="true">
            <span className="float-icon">
              <Activity />
            </span>
            <span className="float-copy">
              <strong>Hands-on learning</strong>
              <span>Practice at your own pace</span>
            </span>
          </div>
          <div className="visual-float float-right" aria-hidden="true">
            <span className="float-icon">
              <Globe />
            </span>
            <span className="float-copy">
              <strong>Community driven</strong>
              <span>Curiosity has no borders</span>
            </span>
          </div>

          <div className="lab-window" aria-hidden="true">
            <div className="lab-window-top">
              <div className="window-dots">
                <span />
                <span />
                <span />
              </div>
              <span className="window-label">TECHGAULE / LAB 01</span>
              <span className="lab-status">
                <span className="status-dot" />
                PRACTICE
              </span>
            </div>

            <div className="lab-canvas">
              <svg className="network-lines" viewBox="0 0 400 220">
                <path d="M200 45 L200 95 M88 112 L165 112 M235 112 L316 112 M200 135 L200 188" />
                <path d="M88 112 L200 45 L316 112 L200 188 Z" />
              </svg>
              <span className="network-node node-top">
                <Code2 />
              </span>
              <span className="network-node node-left">
                <Network />
              </span>
              <span className="network-node network-node-center node-center">
                <ShieldCheck />
              </span>
              <span className="network-node node-right">
                <Globe />
              </span>
              <span className="network-node node-bottom">
                <LockKeyhole />
              </span>
            </div>

            <div className="lab-terminal">
              <span className="terminal-path">~/techgaule/learning-lab</span>
              <span className="terminal-line">
                <span className="terminal-prompt">$</span>
                inspect --network
              </span>
              <span className="terminal-result">
                <Check aria-hidden="true" />
                Explore. Understand. Apply responsibly.
              </span>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
