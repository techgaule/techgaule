import PracticeLabDetail from "./PracticeLabDetail";

export default async function PracticeLabPage({
  params,
}: {
  params: Promise<{ slug: string }>;
}) {
  const { slug } = await params;
  return <PracticeLabDetail slug={slug} />;
}
