import Navbar from "@/components/layout/Navbar";
import Footer from "@/components/layout/Footer";
import Hero from "@/components/home/Hero";
import LearningPaths from "@/components/home/LearningPaths";
import FeaturedChallenges from "@/components/home/FeaturedChallenges";
import Categories from "@/components/home/Categories";
import Community from "@/components/home/Community";
import CTA from "@/components/home/CTA";

export default function Home() {
  return (
    <>
      <Navbar />
      <main id="home">
        <Hero />
        <LearningPaths />
        <FeaturedChallenges />
        <Categories />
        <Community />
        <CTA />
      </main>
      <Footer />
    </>
  );
}
