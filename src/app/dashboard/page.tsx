import Dashboard from "@/components/auth/Dashboard";

export default async function DashboardPage({
  searchParams,
}: {
  searchParams: Promise<{ section?: string | string[] }>;
}) {
  const params = await searchParams;
  const section = Array.isArray(params.section) ? params.section[0] : params.section;
  return <Dashboard initialSection={section === "notifications" ? section : "overview"} />;
}
