import Link from "next/link";
import type { MouseEventHandler, ReactNode } from "react";

type ButtonLinkProps = {
  href: string;
  children: ReactNode;
  variant?: "primary" | "secondary" | "text";
  className?: string;
  onClick?: MouseEventHandler<HTMLAnchorElement>;
};

export default function ButtonLink({
  href,
  children,
  variant = "primary",
  className = "",
  onClick,
}: ButtonLinkProps) {
  return (
    <Link
      className={`button button-${variant} ${className}`.trim()}
      href={href}
      onClick={onClick}
    >
      {children}
    </Link>
  );
}
