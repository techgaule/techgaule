# TechGaule development roadmap

## Phase 0 — Foundation

- [x] Project identity and product book.
- [x] Responsive homepage and official brand assets.
- [x] Initial application/API/database architecture.
- [x] Docker Compose services for frontend, API, PostgreSQL, and Redis/Celery.

## Phase 1 — Website foundation

- [x] Next.js App Router, TypeScript, responsive public homepage.
- [x] Functional account navigation and branded account screens.
- [x] Learning and challenge links backed by real content/routes.

## Phase 2 — Authentication and users (foundation delivered)

- [x] Registration, email/username login, logout, session cookies.
- [x] Argon2id password hashing and password policy.
- [x] Email verification, resend, forgot-password, and reset-token flows.
- [x] Profile editing, password change, and protected dashboard API.
- [x] Platform/organization/team role and permission schema.
- [x] Organization creation, membership-scoped reads, and isolation tests.
- [x] Alembic migration and automated backend tests.
- [ ] SMTP-provider integration and delivery monitoring in deployment.
- [ ] Production PostgreSQL CI and concurrency/rate-limit load testing.
- [x] Draft Terms of Service and Privacy Policy pages with beginner-friendly platform and data-use explanations.
- [ ] Legal review and approval of the Terms of Service, Privacy Policy, and public contact/request procedures.
- [ ] Object-storage production avatar deployment and malware-scanning pipeline.

## Milestone 3 — Dashboard and learning workspace

- [x] Database-backed learning paths, modules, enrollment, and progress.
- [x] Authenticated personalized dashboard with real account and learning totals.
- [x] Profile editing, username uniqueness, and social profile fields.
- [x] PNG/JPEG avatar validation and configurable local storage.
- [x] User activity history and in-app notifications.
- [x] Active-session visibility, individual session revocation, and revoke-other-sessions API.
- [x] Monotonic learning progress with published-module ownership validation.
- [x] Owner-bound avatar retrieval and persistent Compose avatar volume.
- [x] Full learning module resume/detail pages and platform-admin Markdown content authoring.
- [ ] Full account and security settings navigation in a dedicated mobile layout.

## Milestone 4 — Organizations and teams

- [x] Organization creation, editing, archival, visibility, and ownership transfer.
- [x] Scoped organization membership, role changes, removal, leave, and join requests.
- [x] Email-bound, expiring, single-use organization and team invitations.
- [x] Team creation, visibility, member limits, captaincy transfer, and archival.
- [x] Organization/team dashboards, member rosters, and management activity records.
- [x] Private organization/team isolation and backend role enforcement.
- [x] Responsive organization and team management screens.
- [ ] SMTP delivery and PostgreSQL migration/integration checks in CI.
- [ ] Organization and team avatar uploads, moderation, and production object storage.
- [ ] Organization owner/admin audit-log export and retention policy.

## Milestone 5 — CTFd identity bridge and shared practice

- [x] Add a version-pinned CTFd 3.8.9 service, separate PostgreSQL database, Redis, and persistent upload volumes.
- [x] Add stable TechGaule user/team mappings and an expiring, single-use, body-only SSO handoff.
- [x] Add CTFd plugin account provisioning, email-collision rejection, registration blocking, and live membership checks.
- [x] Add the authenticated TechGaule CTF entry page and team selection.
- [x] Document the single shared practice instance/global event boundary and deferred organization-private events.
- [x] Run backend SQLite and PostgreSQL integration tests for grant replay, identity collisions, team authorization, and revocation (39 passed on each).
- [ ] Build and start the CTFd/PostgreSQL Compose services; verify migration, health, and persistent restart behavior.
- [ ] Complete an end-to-end browser SSO and team/scoring test against the pinned CTFd release.
- [ ] Verify CTFd 3.8.9 PostgreSQL compatibility beyond startup before considering production use.

### Milestone 5A — integration verification and hardening

- [x] Confirm official CTFd 3.8.9 documentation recommends MySQL and identifies PostgreSQL compatibility as an operator risk.
- [x] Reproduce the API/worker pip TLS failure and compare host and container DNS/TLS behavior; no TLS verification was disabled.
- [x] Validate Compose configuration interpolation with non-secret placeholders.
- [x] Run existing backend SQLite tests and frontend lint, TypeScript, and production build.
- [x] Reject CTFd API URL overrides outside the internal service endpoint, disable redirects, and test link-ID collision responses.
- [x] Compare verified PyPI TLS from host, Docker bridge, and host-network containers; network mode did not resolve container handshake timeouts.
- [x] Document safe logical CTFd database/uploads backup and isolated restore procedure; existing data volumes remain untouched.
- [x] Build CTFd image and run fresh CTFd migrations on disposable PostgreSQL 17; verify plugin loads and service restarts.
- [x] Run scripted (not browser-based) API-to-CTFd SSO, session access, replay rejection, email-collision rejection, and captain-team mapping.
- [ ] Select the CTFd database engine after backing up and verifying existing CTFd database and upload data.
- [ ] Restore container-to-PyPI TLS connectivity and build API/worker images from the shared backend Dockerfile.
- [ ] If local container egress cannot be restored, obtain approval for a trusted CI runner or approved TLS-validating package proxy before building; verify pinned artifacts and hashes.
- [ ] Start the complete stack using the actual local environment and verify health, migrations, communications, persistence, and restart behavior.
- [ ] Run actual browser SSO plus ordinary team-member, removal, captain-transfer, and cross-organization workflows.
- [ ] Complete production HTTPS, secret management, backup/restore, monitoring, and deployment review.

### Milestone 5B — CTFd-backed challenge workspace (development complete; live validation pending)

- [x] Add authenticated challenge catalogue/detail endpoints backed by the pinned CTFd 3.8.9 user APIs.
- [x] Route submissions, hint unlocks, and protected attachments through the server-side identity mapping; keep CTFd authoritative for scoring and rules.
- [x] Add search, category/difficulty filters, pagination, safe text rendering, and explicit loading/empty/error states.
- [x] Add focused API/plugin tests for identity scope, submissions, hint/attachment behavior, malformed responses, and outages.
- [x] Run backend, plugin, frontend lint/typecheck/build checks and record exact results.
- [ ] Verify the feature against live CTFd and a real browser after M5A deployment blockers are resolved.

### Milestone 6.1 — Challenge authoring, review, and publishing

- [x] Add platform-scoped author/reviewer permissions and challenge draft/review/attachment persistence.
- [x] Add encrypted-at-rest unpublished flags; never return flag plaintext, and clear ciphertext only after confirmed CTFd publication.
- [x] Add safe Markdown rendering, file type/signature checks, archive path checks, per-file/count/total size limits, and owner-bound attachment access.
- [x] Add author draft/edit/submit, independent review/changes-requested/terminal rejection, and audit history.
- [x] Add idempotent CTFd publishing with a hidden-first challenge, static flag, difficulty tag, file uploads, and visible-on-confirmation transition.
- [x] Add responsive authoring, review queue, publication status, and safe preview screens.
- [x] Add focused authorization, encryption, sanitization, upload, publish-failure, idempotency, and migration tests.
- [ ] Verify the API token, CTFd permissions, file upload, and publish/archive flow against the installed live CTFd after M5A blockers are resolved.
- [ ] Confirm deployed CTFd attachment storage is isolated from the TechGaule frontend origin and complete the staging attachment checks.

M6.1 enables only CTFd's `standard` challenge type. Dynamic challenge support remains disabled until its presence and API contract are verified in the deployed CTFd/plugin configuration. Expected flags are held as Fernet ciphertext while unpublished and removed only after CTFd confirms successful publication. M6.2 allows retry only when a CTFd ID is known. Ambiguous create outcomes enter `reconciliation_required`; a publisher must verify one unique CTFd record and bind its ID before retry. A stale operation with no known ID is quarantined, never retried as a new create. M5A remains blocked.

### Milestone 6.2 — Challenge administration and operational management

- [x] Add a publisher-permission-gated administration dashboard with lifecycle counts, search, filters, and pagination.
- [x] Track Draft, In Review, Changes Requested, Approved, Publishing, Published, Publishing Failed, Reconciliation Required, and Archived states with server/database-enforced transitions.
- [x] Add conditional publish claims, safe retries for known CTFd challenge IDs, retry history, timestamps, and redacted errors.
- [x] Quarantine ambiguous create outcomes, recover stale publishing attempts, and support administrator-confirmed reconciliation without a second create.
- [x] Add published challenge metadata/history, supported CTFd status verification, and archive-by-hide behavior without deleting CTFd challenges.
- [x] Complete lifecycle audit events without persisting flags, credentials, or attachment content.
- [x] Add responsive administration, failure/retry, CTFd verification, and archive-confirmation interfaces.
- [x] Add permission, transition, retry/idempotency, concurrency, outage, history/redaction, and migration tests.
- [ ] Validate the admin token and operation behavior against the live pinned CTFd after M5A blockers are resolved.

The automated CTFd checks use mocked API responses. The pinned 3.8.9 source confirms supported challenge GET/PATCH, flag/tag list APIs, and deterministic file `location` updates, but no live API token, CTFd service, or deployment was used. M5A remains blocked; no Compose services or API/worker images were started or rebuilt.

Verification on 2026-12-02: the focused challenge-management and migration tests passed (25 tests), followed by the full backend suite (78 tests). Both used the existing project `.venv` with its pinned requirements and Python 3.14.2; API fixtures used local SQLite and migration tests used disposable in-memory SQLite. The backend image targets Python 3.12, so Python 3.12 runtime behavior remains unverified. The initial collection error was reproduced with the global `/usr/local/py-utils/bin/pytest`, whose isolated interpreter lacks FastAPI; invoking pytest through `.venv/bin/python` resolves the environment mismatch. Frontend ESLint, TypeScript, and production build passed. No live CTFd integration or project database migration was run; the M5A and live-publish checks remain pending.

### Milestone 6.3 — CTF dashboard statistics connector

- [x] Add authenticated personal CTF statistics using the current user's mapped CTFd identity only.
- [x] Add `platform.admin`-gated aggregate counts, category/difficulty distributions, and most-solved visible challenges.
- [x] Validate upstream responses, distinguish unavailable metadata from zero values, and avoid returning hidden challenge details.
- [x] Cache results for 30 seconds; serve eligible last-known data for up to five minutes only during upstream 502/503/504 failures.
- [x] Add a responsive learner dashboard section with personal progress and permission-aware platform aggregates.
- [x] Add mocked CTFd tests for identity scope, authorization, malformed data, empty/unavailable cases, cache behavior, and hidden challenge filtering.
- [ ] Verify API behavior against the live pinned CTFd after M5A deployment blockers are resolved.

The implementation uses only CTFd 3.8.9 self-service solve/fail/challenge APIs and administrator challenge/solve/submission-count APIs. CTFd's aggregate solve endpoint does not expose solve timestamps, so aggregate recent activity is unavailable; personal recent solves use the authenticated user's `/users/me/solves`. Automated M6.3 tests are mocked; no live CTFd integration or deployment was performed.

Verification: the full backend suite passed (87 tests) using the existing project `.venv`; frontend `pnpm lint`, `pnpm exec tsc --noEmit`, and `pnpm build` passed. The plugin unittest suite could not be collected because Flask/CTFd runtime packages are not installed in the local environment; plugin source and tests passed `py_compile`. No M6.3 database migration, Docker operation, or live CTFd request was run.

## Phase 6 — CTF challenge operations

- [ ] Populate the shared CTFd instance with reviewed practice challenges, categories, and difficulty levels.
- [x] Establish TechGaule platform author/reviewer permissions and safe challenge-file handling.
- [x] Add a TechGaule dashboard connector for CTFd challenge and score statistics (M6.3; live validation pending).

## Phase 4 — Learning features

- [x] Learning paths, lessons, progress, and server-calculated achievements.
- [ ] Challenge explanations and solution unlock policy.

Academy implementation update (2026-12-03): enrolled learners can open paths and lessons, resume progress, and mark modules complete. Platform administrators can author sanitized Markdown lesson content. Achievement badges are calculated from server-side progress. Automated verification was not run for this update, and lesson materials still need authoring and review.

## Phase 5 — Security and production readiness

- [ ] Independent security assessment and remediation.
- [ ] Production HTTPS/reverse proxy, secrets manager, monitoring, backups, restore tests.
- [ ] Email verification and password-reset end-to-end testing against configured SMTP.
- [ ] PostgreSQL restore, migration, and multi-instance session/rate-limit tests.

## Phase 7 — Launch

- [ ] Publish reviewed learning materials and challenges.
- [ ] Staging beta, feedback, and accessibility review.
- [ ] Production deployment approval.

## Future — competition hosting

- [ ] Competition/event management, scoreboard, analytics, certificates, and billing.

## M7.3 — first platform administrator provisioning

- [x] Add an operator-only CLI that promotes an existing active, email-verified account without a public privilege-grant endpoint.
- [x] Require a temporary independently generated bootstrap token; serialize concurrent runs and permanently reject replays or any existing platform administrator.
- [x] Write the role grant and secret-free bootstrap audit event atomically; document setup and out-of-band recovery expectations.
- [x] Verify invalid-token, ineligible-user, replay, existing-admin, concurrency, and public authorization-boundary cases.

Verification on 2026-12-02: the full backend suite passed (103 tests) with `TEST_DATABASE_URL` unset, using the existing `.venv` and isolated SQLite test databases. Migration tests ran only against in-memory SQLite. No project database, Docker service, or existing volume was accessed.

## M7.4 — account experience and legal foundation

- [x] Reuse environment-configured SMTP for registration verification and password recovery; add per-account and per-client hourly throttles with generic responses for known, unknown, and suppressed requests.
- [x] Keep one-time email tokens hashed, expiring, and single-use; suppress SMTP exception details and ensure unexpected API 5xx details are not shown in the frontend.
- [x] Add an authenticated active-session list, individual revocation (including the current session), and revoke-other-sessions action, all scoped to the signed-in user and audited.
- [x] Add account settings controls with loading, error, success, and responsive states; preserve CSRF on session mutations.
- [x] Publish draft Terms of Service and Privacy Policy pages and link them from authentication, registration, and the site footer.
- [ ] Verify real SMTP delivery and provider outage monitoring in staging.
- [ ] Complete legal review and define the actual privacy-request, contact, retention, and account-closure procedures.
- [ ] Exercise session revocation and email rate limits against the supported PostgreSQL deployment with concurrency/load tests.

Verification on 2026-12-02: the full backend suite passed (109 tests) using the existing project `.venv` with `TEST_DATABASE_URL` unset; API and migration fixtures used isolated SQLite databases. SMTP delivery tests use mocked transport objects only; no live email was sent. `pnpm lint`, `pnpm exec tsc --noEmit`, and `pnpm build` passed, and the local home, Terms, and Privacy routes returned HTTP 200. No project database migration, Docker operation, or volume operation was performed.

## Pre-launch CTFd and trust verification

- [x] Add a staging-only [CTFd pre-launch smoke checklist](./ctfd-pre-launch-smoke-checklist.md) for identity/team mapping, least-privilege tokens, solve and hint scoring, attachment delivery, and outage recovery.
- [x] Add a draft Rules of Engagement & Ethics page and footer link alongside the draft Terms and Privacy pages.
- [ ] Execute the checklist against staging with dedicated test accounts; no live CTFd checks were run for this slice.
- [ ] Complete legal/operator review and publish a monitored security contact before public registration.
- [ ] Confirm the deployed file-storage domain/origin and validate forced-download headers on real CTFd attachments.
