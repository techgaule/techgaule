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
  const production = process.env.NODE_ENV === "production";
  const configured = production ? "" : process.env.NEXT_PUBLIC_API_URL?.trim();
  const base = (configured || (production ? "/api/v1" : "http://localhost:8000/api/v1")).replace(/\/+$/, "");
  return base.endsWith("/api/v1") ? base : `${base}/api/v1`;
}

export function apiUrl(path: string): string {
  return `${apiBaseUrl()}${path}`;
}

async function fetchApi(input: string, init?: RequestInit): Promise<Response> {
  try {
    return await fetch(input, init);
  } catch {
    throw new ApiError("Could not reach the TechGaule service. Please try again shortly.", 0);
  }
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
    const csrfResponse = await fetchApi(apiUrl("/auth/csrf"), {
      credentials: "include",
      cache: "no-store",
    });
    if (!csrfResponse.ok) {
      throw await responseError(csrfResponse);
    }
    const csrf = (await csrfResponse.json()) as { csrf_token: string };
    headers.set("X-CSRF-Token", csrf.csrf_token);
  }

  const response = await fetchApi(apiUrl(path), {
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
