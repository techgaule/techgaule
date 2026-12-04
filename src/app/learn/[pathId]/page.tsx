import { Suspense } from "react";
import LearningPathScreen from "./LearningPathScreen";

export default function LearningPathPage({ params }: { params: Promise<{ pathId: string }> }) {
  return <Suspense fallback={<main className="account-page"><div className="account-container"><p className="auth-loading" role="status">Loading your path…</p></div></main>}><ResolvedLearningPath params={params} /></Suspense>;
}

async function ResolvedLearningPath({ params }: { params: Promise<{ pathId: string }> }) {
  const { pathId } = await params;
  return <LearningPathScreen pathId={pathId} />;
}
