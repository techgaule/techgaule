import { NextRequest, NextResponse } from "next/server";

const protectedPrefixes = [
  "/dashboard",
  "/profile",
  "/learn",
  "/challenges",
  "/ctf",
  "/challenge-management",
  "/academy",
  "/organizations",
  "/teams",
  "/invitations",
];

export function proxy(request: NextRequest) {
  const { pathname, search } = request.nextUrl;
  const isProtected = protectedPrefixes.some(
    (prefix) => pathname === prefix || pathname.startsWith(`${prefix}/`),
  );

  // This cookie-presence check is only an early UX gate. AuthGate and the API
  // verify the actual session before rendering or returning protected data.
  if (isProtected && !request.cookies.has("tg_session")) {
    const loginUrl = new URL("/login", request.url);
    loginUrl.searchParams.set("next", `${pathname}${search}`);
    return NextResponse.redirect(loginUrl);
  }

  return NextResponse.next();
}

export const config = {
  matcher: [
    "/dashboard/:path*",
    "/profile/:path*",
    "/learn/:path*",
    "/challenges/:path*",
    "/ctf/:path*",
    "/challenge-management/:path*",
    "/academy/:path*",
    "/organizations/:path*",
    "/teams/:path*",
    "/invitations/:path*",
  ],
};
