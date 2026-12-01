import Link from "next/link";
import { ArrowUpRight } from "lucide-react";
import { challengeCategories } from "@/data/homepage";
import SectionHeading from "@/components/ui/SectionHeading";

export default function Categories() {
  return (
    <section className="section section-soft" id="labs">
      <div className="container">
        <SectionHeading
          eyebrow="Explore the field"
          title="Find your focus"
          description="Cybersecurity is broad. Explore a category that sparks your curiosity and build practical knowledge at your own pace."
        />
        <div className="category-grid">
          {challengeCategories.map(({ name, icon: Icon }) => (
            <Link className="category-card" href="#challenges" key={name}>
              <span className="icon-tile">
                <Icon aria-hidden="true" />
              </span>
              <strong>{name}</strong>
              <ArrowUpRight aria-hidden="true" />
            </Link>
          ))}
        </div>
      </div>
    </section>
  );
}
