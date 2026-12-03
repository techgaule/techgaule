import LearningModuleScreen from "./LearningModuleScreen";

export default async function LearningModulePage({ params }: { params: Promise<{ pathId: string; moduleSlug: string }> }) {
  const { pathId, moduleSlug } = await params;
  return <LearningModuleScreen pathId={pathId} moduleSlug={moduleSlug} />;
}
