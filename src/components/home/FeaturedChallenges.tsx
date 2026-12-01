import Link from "next/link";
import { ArrowRight, Clock3, Trophy } from "lucide-react";
import { featuredChallenges } from "@/data/homepage";
import ButtonLink from "@/components/ui/ButtonLink";
import SectionHeading from "@/components/ui/SectionHeading";

export default function FeaturedChallenges() {
  return (
    <section className="section challenge-section" id="challenges">
      <div className="container">
        <SectionHeading
          eyebrow="Learn by doing"
          title="Test Your Skills"
          description="Take a first look at the kinds of practical puzzles you can explore as your CTF journey grows."
        />
        <div className="challenge-grid">
          {featuredChallenges.map((challenge) => (
            <article className="challenge-card" key={challenge.name}>
              <div className="challenge-topline">
                <span className="challenge-category">{challenge.category}</span>
                <span className="preview-pill">{challenge.status}</span>
              </div>
              <h3>{challenge.name}</h3>
              <p className="challenge-summary">{challenge.description}</p>
              <div className="challenge-meta">
                <span
                  className={`difficulty difficulty-${challenge.difficulty.toLowerCase()}`}
                >
                  <span className="difficulty-dot" />
                  {challenge.difficulty}
                </span>
                <span className="meta-separator" aria-hidden="true" />
                <Clock3 aria-hidden="true" size={14} />
                <span>{challenge.estimatedTime}</span>
              </div>
              <div className="challenge-footer">
                <span className="challenge-points">
                  <Trophy aria-hidden="true" />
                  {challenge.points} points
                </span>
                <Link className="path-link" href="#challenges">
                  Preview <ArrowRight aria-hidden="true" />
                </Link>
              </div>
            </article>
          ))}
        </div>
        <div className="section-action">
          <ButtonLink href="#labs" variant="secondary">
            Explore All Challenges <ArrowRight aria-hidden="true" />
          </ButtonLink>
        </div>
      </div>
    </section>
  );
}
