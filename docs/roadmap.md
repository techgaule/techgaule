# TechGaule development roadmap

## Phase 0 — Foundation

- [x] Project identity and product book.
- [x] Responsive homepage and official brand assets.
- [x] Initial application/API/database architecture.
- [x] Docker Compose services for frontend, API, PostgreSQL, and Redis/Celery.

## Phase 1 — Website foundation

- [x] Next.js App Router, TypeScript, responsive public homepage.
- [x] Functional account navigation and branded account screens.
- [ ] Learning and challenge links backed by real content/routes.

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
- [ ] Legal Terms and Conditions and privacy notice approved by TechGaule.
- [ ] Object-storage production avatar deployment and malware-scanning pipeline.

## Milestone 3 — Dashboard and learning workspace

- [x] Database-backed learning paths, modules, enrollment, and progress.
- [x] Authenticated personalized dashboard with real account and learning totals.
- [x] Profile editing, username uniqueness, and social profile fields.
- [x] PNG/JPEG avatar validation and configurable local storage.
- [x] User activity history and in-app notifications.
- [x] Active-session visibility and individual revocation API.
- [x] Monotonic learning progress with published-module ownership validation.
- [x] Owner-bound avatar retrieval and persistent Compose avatar volume.
- [ ] Full learning module resume/detail pages and content authoring.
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

## Phase 6 — CTF challenge operations

- [ ] Populate the shared CTFd instance with reviewed practice challenges, categories, and difficulty levels.
- [ ] Establish CTFd challenge author/reviewer permissions and safe challenge-file handling.
- [ ] Add a TechGaule dashboard connector for CTFd challenge and score statistics.

## Phase 4 — Learning features

- [ ] Learning paths, lessons, progress, and achievements.
- [ ] Challenge explanations and solution unlock policy.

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
