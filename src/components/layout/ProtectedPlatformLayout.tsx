import type { ReactNode } from "react";
import AuthGate from "@/components/auth/AuthGate";
import PlatformShell from "@/components/layout/PlatformShell";

export default function ProtectedPlatformLayout({ children }: { children: ReactNode }) {
  return (
    <AuthGate>
      <PlatformShell>{children}</PlatformShell>
    </AuthGate>
  );
}
