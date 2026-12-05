import ChallengesClient from "@/app/challenges/ChallengesClient";

type ChallengeSearchParams = {
  q?: string | string[];
  challenge?: string | string[];
};

function firstParam(value: string | string[] | undefined): string {
  return Array.isArray(value) ? value[0] ?? "" : value ?? "";
}

export default async function ChallengesPage({
  searchParams,
}: {
  searchParams: Promise<ChallengeSearchParams>;
}) {
  const params = await searchParams;
  const initialQuery = firstParam(params.q).slice(0, 120);
  const requestedChallenge = Number(firstParam(params.challenge));
  const initialChallengeId = Number.isSafeInteger(requestedChallenge) && requestedChallenge > 0
    ? requestedChallenge
    : null;

  return (
    <ChallengesClient
      key={`${initialQuery}:${initialChallengeId ?? ""}`}
      initialQuery={initialQuery}
      initialChallengeId={initialChallengeId}
    />
  );
}
