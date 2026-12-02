export type ApiUser = {
  id: string;
  username: string;
  email: string;
  full_name: string;
  profile_picture_url: string | null;
  biography: string | null;
  country: string | null;
  website: string | null;
  github_url: string | null;
  linkedin_url: string | null;
  email_verified: boolean;
  status: string;
  created_at: string;
  last_login_at: string | null;
};

type ApiErrorPayload = {
  detail?: string | { msg?: string }[];
};

export class ApiError extends Error {
  status: number;

  constructor(message: string, status: number) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

function apiBaseUrl(): string {
  const configured = process.env.NEXT_PUBLIC_API_URL?.trim();
  return (configured || "http://localhost:8000/api/v1").replace(/\/+$/, "");
}

export function apiUrl(path: string): string {
  return `${apiBaseUrl()}${path}`;
}

async function responseError(response: Response): Promise<ApiError> {
  if (response.status >= 500) {
    return new ApiError(
      "The service is temporarily unavailable. Please try again later.",
      response.status,
    );
  }

  let message = `Request failed (${response.status}).`;
  try {
    const body = (await response.json()) as ApiErrorPayload;
    if (typeof body.detail === "string") {
      message = body.detail;
    } else if (Array.isArray(body.detail) && body.detail.length > 0) {
      message = body.detail.map((entry) => entry.msg).filter(Boolean).join(" ");
    }
  } catch {
    // Keep the status-based message for empty or non-JSON API responses.
  }
  return new ApiError(message, response.status);
}

export async function apiRequest<T>(
  path: string,
  init: RequestInit = {},
): Promise<T> {
  const method = (init.method || "GET").toUpperCase();
  const headers = new Headers(init.headers);
  if (init.body && !(init.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  if (!["GET", "HEAD", "OPTIONS"].includes(method)) {
    const csrfResponse = await fetch(apiUrl("/auth/csrf"), {
      credentials: "include",
      cache: "no-store",
    });
    if (!csrfResponse.ok) {
      throw await responseError(csrfResponse);
    }
    const csrf = (await csrfResponse.json()) as { csrf_token: string };
    headers.set("X-CSRF-Token", csrf.csrf_token);
  }

  const response = await fetch(apiUrl(path), {
    ...init,
    method,
    headers,
    credentials: "include",
    cache: "no-store",
  });
  if (!response.ok) {
    throw await responseError(response);
  }
  if (response.status === 204) {
    return undefined as T;
  }
  return (await response.json()) as T;
}
