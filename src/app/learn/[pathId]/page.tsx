import LearningPathScreen from "./LearningPathScreen";

export default async function LearningPathPage({ params }: { params: Promise<{ pathId: string }> }) {
  const { pathId } = await params;
  return <LearningPathScreen pathId={pathId} />;
}
