import { ArrowRight, Check, HeartHandshake, MapPin, ShieldCheck } from "lucide-react";
import ButtonLink from "@/components/ui/ButtonLink";
import SectionHeading from "@/components/ui/SectionHeading";

export default function Community() {
  return (
    <section className="section community-section" id="community">
      <div className="container community-grid">
        <div className="community-copy">
          <SectionHeading
            eyebrow="A place to grow"
            title="Learn Together. Grow Together."
            description="TechGaule is a community where learners and cybersecurity enthusiasts share knowledge, solve challenges, and build practical skills."
          />
          <ButtonLink href="#get-started">
            Join Community <ArrowRight aria-hidden="true" />
          </ButtonLink>
        </div>

        <aside className="community-card" aria-label="TechGaule community values">
          <div className="community-card-top">
            <span className="icon-tile">
              <HeartHandshake aria-hidden="true" />
            </span>
            <span>
              <strong>Curiosity over credentials</strong>
              <span>Everyone starts somewhere.</span>
            </span>
          </div>
          <div className="community-divider" />
          <div className="community-principle">
            <Check aria-hidden="true" />
            Learn and share with respect
          </div>
          <div className="community-principle">
            <ShieldCheck aria-hidden="true" />
            Practice ethically and responsibly
          </div>
          <div className="community-principle">
            <MapPin aria-hidden="true" />
            Nepal roots, a welcome for everyone
          </div>
        </aside>
      </div>
    </section>
  );
}
