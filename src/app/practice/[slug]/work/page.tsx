import PracticeLabWorkspace from "@/app/practice/PracticeLabWorkspace";

export default async function PracticeLabWorkPage({
  params,
  searchParams,
}: {
  params: Promise<{ slug: string }>;
  searchParams: Promise<{ attempt_id?: string | string[] }>;
}) {
  const [{ slug }, query] = await Promise.all([params, searchParams]);
  const rawAttemptId = query.attempt_id;
  const attemptId = Array.isArray(rawAttemptId) ? rawAttemptId[0] : rawAttemptId;
  return <PracticeLabWorkspace slug={slug} attemptId={attemptId ?? ""} />;
}
