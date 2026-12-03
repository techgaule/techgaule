import Link from "next/link";
import { ArrowRight } from "lucide-react";
import { learningPaths } from "@/data/homepage";
import SectionHeading from "@/components/ui/SectionHeading";

export default function LearningPaths() {
  return (
    <section className="section" id="learn">
      <div className="container">
        <SectionHeading
          eyebrow="Learn with a direction"
          title="Choose Your Learning Path"
          description="Start with the foundations or follow your curiosity into a focused security topic. Build understanding one practical step at a time."
        />
        <div className="path-grid">
          {learningPaths.map(({ title, description, icon: Icon }) => (
            <article className="path-card" key={title}>
              <span className="icon-tile">
                <Icon aria-hidden="true" />
              </span>
              <h3>{title}</h3>
              <p>{description}</p>
              <Link className="path-link" href="/learn">
                Explore path <ArrowRight aria-hidden="true" />
              </Link>
            </article>
          ))}
        </div>
      </div>
    </section>
  );
}
