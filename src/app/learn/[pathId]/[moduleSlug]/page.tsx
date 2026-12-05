import { Suspense } from "react";
import LearningModuleScreen from "./LearningModuleScreen";

export const instant = false;

export default function LearningModulePage({ params }: { params: Promise<{ pathId: string; moduleSlug: string }> }) {
  return <Suspense fallback={<main className="account-page"><div className="account-container"><p className="auth-loading" role="status">Loading lesson…</p></div></main>}><ResolvedLearningModule params={params} /></Suspense>;
}

async function ResolvedLearningModule({ params }: { params: Promise<{ pathId: string; moduleSlug: string }> }) {
  const { pathId, moduleSlug } = await params;
  return <LearningModuleScreen pathId={pathId} moduleSlug={moduleSlug} />;
}
