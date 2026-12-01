import { ArrowRight } from "lucide-react";
import ButtonLink from "@/components/ui/ButtonLink";

export default function CTA() {
  return (
    <section className="cta-section" id="get-started">
      <div className="container">
        <div className="cta-panel">
          <div className="cta-copy">
            <h2>Your Cybersecurity Journey Starts Here.</h2>
            <p>
              Start learning, practice your skills, and become part of the next
              generation of cybersecurity professionals.
            </p>
          </div>
          <ButtonLink href="/register">
            Get Started <ArrowRight aria-hidden="true" />
          </ButtonLink>
        </div>
      </div>
    </section>
  );
}
