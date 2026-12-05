import type { ReactNode } from "react";
import ProtectedPlatformLayout from "@/components/layout/ProtectedPlatformLayout";

export default function PracticeAdminLayout({ children }: { children: ReactNode }) {
  return <ProtectedPlatformLayout>{children}</ProtectedPlatformLayout>;
}
