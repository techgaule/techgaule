import type { Metadata } from "next";
import { Suspense } from "react";
import LearningPathScreen from "./LearningPathScreen";

export const metadata: Metadata = {
  title: "Learning Path — TechGaule",
  description: "Continue your cybersecurity learning path with guided modules and hands-on practice from TechGaule.",
  openGraph: {
    type: "website",
    title: "Learning Path — TechGaule",
    description: "Continue your cybersecurity learning path with guided modules and hands-on practice from TechGaule.",
  },
  twitter: {
    card: "summary_large_image",
    title: "Learning Path — TechGaule",
    description: "Continue your cybersecurity learning path with guided modules and hands-on practice from TechGaule.",
  },
};

export function generateStaticParams() {
  return [];
}

export default function LearningPathPage({ params }: { params: Promise<{ pathId: string }> }) {
  return <Suspense fallback={<main className="account-page"><div className="account-container"><p className="auth-loading" role="status">Loading your path…</p></div></main>}><ResolvedLearningPath params={params} /></Suspense>;
}

async function ResolvedLearningPath({ params }: { params: Promise<{ pathId: string }> }) {
  const { pathId } = await params;
  return <LearningPathScreen pathId={pathId} />;
}
