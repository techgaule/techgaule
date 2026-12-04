import assert from "node:assert/strict";
import { test } from "node:test";

import { ApiError, apiRequest, apiUrl } from "../../src/shared/api/client.ts";

function jsonResponse(value, status = 200) {
  return new Response(JSON.stringify(value), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

test("production API calls stay same-origin when a legacy API URL is still set", () => {
  const previousEnvironment = process.env.NODE_ENV;
  const previousApiUrl = process.env.NEXT_PUBLIC_API_URL;
  process.env.NODE_ENV = "production";
  process.env.NEXT_PUBLIC_API_URL = "https://api.example.test/api/v1";

  try {
    assert.equal(apiUrl("/auth/me"), "/api/v1/auth/me");
  } finally {
    if (previousEnvironment === undefined) delete process.env.NODE_ENV;
    else process.env.NODE_ENV = previousEnvironment;
    if (previousApiUrl === undefined) delete process.env.NEXT_PUBLIC_API_URL;
    else process.env.NEXT_PUBLIC_API_URL = previousApiUrl;
  }
});

test("GET requests include cookies, disable caching, and do not request CSRF", async (t) => {
  const calls = [];
  t.mock.method(globalThis, "fetch", async (input, init) => {
    calls.push({ input, init });
    return jsonResponse({ username: "learner" });
  });

  assert.deepEqual(await apiRequest("/auth/me"), { username: "learner" });
  assert.equal(calls.length, 1);
  assert.equal(calls[0].input, apiUrl("/auth/me"));
  assert.equal(calls[0].init.credentials, "include");
  assert.equal(calls[0].init.cache, "no-store");
  assert.equal(calls[0].init.method, "GET");
});

test("mutations fetch CSRF first and send the token with the original request", async (t) => {
  const calls = [];
  t.mock.method(globalThis, "fetch", async (input, init) => {
    calls.push({ input, init });
    return calls.length === 1
      ? jsonResponse({ csrf_token: "csrf-test-token" })
      : jsonResponse({ accepted: true });
  });

  const result = await apiRequest("/organizations", {
    method: "POST",
    body: JSON.stringify({ name: "Example" }),
  });

  assert.deepEqual(result, { accepted: true });
  assert.equal(calls.length, 2);
  assert.equal(calls[0].input, apiUrl("/auth/csrf"));
  assert.equal(calls[0].init.credentials, "include");
  assert.equal(calls[0].init.cache, "no-store");
  assert.equal(calls[1].input, apiUrl("/organizations"));
  assert.equal(calls[1].init.method, "POST");
  assert.equal(calls[1].init.credentials, "include");
  assert.equal(calls[1].init.cache, "no-store");
  assert.equal(calls[1].init.headers.get("X-CSRF-Token"), "csrf-test-token");
  assert.equal(calls[1].init.headers.get("Content-Type"), "application/json");
});

test("FormData mutations preserve the browser-generated content type", async (t) => {
  const calls = [];
  t.mock.method(globalThis, "fetch", async (input, init) => {
    calls.push({ input, init });
    return calls.length === 1
      ? jsonResponse({ csrf_token: "csrf-test-token" })
      : jsonResponse({ uploaded: true });
  });
  const formData = new FormData();
  formData.set("file", new Blob(["content"]), "sample.txt");

  await apiRequest("/users/me/avatar", { method: "POST", body: formData });

  assert.equal(calls[1].init.body, formData);
  assert.equal(calls[1].init.headers.has("Content-Type"), false);
  assert.equal(calls[1].init.headers.get("X-CSRF-Token"), "csrf-test-token");
});

test("204 responses resolve to undefined", async (t) => {
  let calls = 0;
  t.mock.method(globalThis, "fetch", async () => {
    calls += 1;
    return calls === 1
      ? jsonResponse({ csrf_token: "csrf-test-token" })
      : new Response(null, { status: 204 });
  });

  assert.equal(await apiRequest("/auth/logout", { method: "POST" }), undefined);
});

test("server errors remain generic while client validation details are preserved", async (t) => {
  t.mock.method(globalThis, "fetch", async () =>
    jsonResponse({ detail: "database password leaked" }, 503));

  await assert.rejects(apiRequest("/auth/me"), (error) => {
    assert.ok(error instanceof ApiError);
    assert.equal(error.status, 503);
    assert.equal(error.message, "The service is temporarily unavailable. Please try again later.");
    return true;
  });

  t.mock.reset();
  t.mock.method(globalThis, "fetch", async () =>
    jsonResponse({ detail: [{ msg: "Email is invalid." }, { msg: "Password is too short." }] }, 422));

  await assert.rejects(apiRequest("/auth/register"), (error) => {
    assert.ok(error instanceof ApiError);
    assert.equal(error.status, 422);
    assert.equal(error.message, "Email is invalid. Password is too short.");
    return true;
  });
});

test("failed CSRF requests stop before the protected mutation", async (t) => {
  const calls = [];
  t.mock.method(globalThis, "fetch", async (input) => {
    calls.push(input);
    return jsonResponse({ detail: "CSRF rejected." }, 403);
  });

  await assert.rejects(apiRequest("/auth/logout", { method: "POST" }), (error) => {
    assert.ok(error instanceof ApiError);
    assert.equal(error.status, 403);
    assert.equal(error.message, "CSRF rejected.");
    return true;
  });
  assert.deepEqual(calls, [apiUrl("/auth/csrf")]);
});
