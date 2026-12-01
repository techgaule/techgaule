# TechGaule application architecture

## Service boundaries

- **Next.js** serves the public website and account screens.
- **FastAPI** is the authority for authentication, profile updates, authorization, and application API data.
- **PostgreSQL** stores TechGaule identities, sessions, profile records, roles, permissions, organizations, teams, token digests, rate-limit records, and audit events.
- **Redis/Celery** are included as a background-job foundation. No product tasks are queued yet.
- **CTFd 3.8.9** runs as a separate service with its own PostgreSQL database, Redis instance, credentials, uploads volume, and runtime. TechGaule's application database contains only stable identity/team mappings and short-lived SSO grant digests; it never contains CTFd tables or shares database credentials.

The browser talks to FastAPI at `NEXT_PUBLIC_API_URL`. Authentication uses opaque random session cookies; the database stores only SHA-256 digests of session and one-time tokens. Session cookies are HttpOnly, SameSite=Lax, and Secure when `COOKIE_SECURE=true`. Unsafe requests require a CSRF cookie/header pair and an allowed browser Origin. Runtime configuration accepts only `development`, `test`, `staging`, or `production`; Secure cookies are mandatory outside development, and production origins must use HTTPS.

## Identity and authorization

The `users` table stores login identifiers and Argon2id password hashes. One-to-one `user_profiles` holds editable public profile details. Platform roles are attached by `user_roles`; organization and team roles are attached only through their membership rows. The migration seeds roles and permission keys but intentionally does not seed a super-admin account. No public API can grant platform roles.

Organization and team roles are separate from platform roles and are stored only on scoped membership rows. Organization reads are scoped by the requested organization and current user; non-members receive 404 for private organizations. Public organizations can be discovered, but membership is still required for protected organization actions. Private team detail and roster access is limited to team members and organization managers; a team captain may manage their team without receiving organization-manager permissions. Team access also requires active membership in its parent organization.

## Database ownership

Alembic migrations manage the TechGaule schema. Both PostgreSQL databases and both Redis services have no host-published ports in Compose; the frontend, API, and CTFd web service are bound to loopback for local use. Do not point the TechGaule `DATABASE_URL` at the CTFd database. CTFd 3.8.9's upstream deployment defaults recommend MySQL; this deployment adds `psycopg2-binary` to the version-pinned image to use PostgreSQL, which remains an operator-risk compatibility choice requiring explicit integration testing before production.

### Milestone 5A verification status — 2026-12-01

The official [CTFd installation guide](https://docs.ctfd.io/docs/deployment/installation/) says MySQL is recommended, while PostgreSQL is tested but uncommon and may be deprecated. PostgreSQL 17 is therefore retained only as the current local configuration; this is not a production compatibility approval. The existing `techgaule_ctfd-postgres-data` and `techgaule_ctfd-data` volumes must be backed up and their contents verified before any database-engine change. The local `.env` and database credentials were unavailable during this verification, so no database switch, backup, or migration was attempted. Preserve both original volumes and the matching environment configuration as the rollback source; plan and rehearse a CTFd-specific data migration and restore before switching to MySQL.

The host resolves PyPI and files.pythonhosted.org and completes TLS 1.3 with normal certificate verification; downloading the pinned FastAPI wheel from the host succeeded. The Python 3.12.16 API base image has pip 25.0.1 and a CA bundle, and container DNS resolves PyPI over IPv4 and IPv6. TCP/443 connects from containers, but verified TLS handshakes time out from both the Docker bridge and host network modes. The bridge and host interface MTU are both 1500; host IPv6 is unrouted, but forced IPv4 container TLS fails too. No proxy variables or Docker daemon proxy settings were found. This isolates the failure to container-originated outbound TLS egress in this environment; the precise firewall/filtering/packet-path mechanism is not identifiable from available container access. It is not a DNS failure or a demonstrated CA-chain error. Do not change MTU, DNS, CA trust, package pins, or TLS settings without evidence. No TLS bypass, unverified package download, or mirror was used; API and worker builds remain blocked pending infrastructure-level network investigation.

If container egress cannot be restored, an owner-approved trusted CI runner or approved internal package proxy may be considered. Do not send this repository to an unapproved runner. Any proxy must use verified TLS and preserve dependency pins; validate downloaded artifacts against trusted package hashes where available. Neither alternative has been configured or tested.

Verification executed: 39 backend tests passed with SQLite and the same 39 passed against a disposable PostgreSQL 17 database; all four TechGaule Alembic migrations upgraded successfully. Frontend lint, TypeScript checking, and production build passed. Compose interpolation validation passed with placeholders, not actual credentials. The CTFd custom image built, clean CTFd migrations reached `48d8250d19bd` on a separate disposable PostgreSQL 17 database, the identity plugin loaded, and the isolated CTFd service served its setup page and returned HTTP 200 after restart. An API-backed SSO handoff provisioned a CTFd user/team, established a CTFd session, and allowed `/challenges`; replay was rejected (401), and a CTFd email collision was rejected (409) without linking the TechGaule mapping. An authorized TechGaule team captain was also provisioned into the corresponding CTFd team. These were scripted HTTP tests, not browser automation. Focused API tests cover invalid/missing integration credentials, expired/replayed grants, duplicate CTFd IDs, removed membership, and account suspension; plugin tests cover unsafe API URLs/return URLs, redirects, outages, timeouts, and empty successful link responses.

The full Compose stack was not started: no local `.env` or credentials were present, and API/worker image builds remain blocked by container PyPI egress. Tests used disposable PostgreSQL and Redis resources, not the existing named CTFd volumes. Actual browser automation, verified-email delivery, ordinary team-member and captain-transfer end-to-end flows, CTFd data import/export, persistence of named uploads, and production HTTPS remain unverified. All six pre-existing volumes (`techgaule_avatar-data`, `techgaule_ctfd-data`, `techgaule_ctfd-postgres-data`, `techgaule_ctfd-redis-data`, `techgaule_postgres-data`, `techgaule_redis-data`) were confirmed present and left untouched. The CTFd PostgreSQL deployment remains a documented operator risk, not a production compatibility approval; do not mark Milestone 5 complete.

### CTFd data backup and restore planning

Do not migrate the current CTFd PostgreSQL data until a backup has been created and restored successfully in an isolated test environment. With the Compose stack and its real `.env` running, create a logical CTFd database backup and a separate uploads archive; keep both outside the repository and restrict access:

```sh
docker compose exec -T ctfd-postgres sh -c 'pg_dump -Fc -U "$POSTGRES_USER" -d "$POSTGRES_DB"' > "$HOME/ctfd-postgres.dump"
docker run --rm --mount type=volume,source=techgaule_ctfd-data,target=/uploads,readonly alpine:3.21 tar -C /uploads -czf - . > "$HOME/ctfd-uploads.tar.gz"
```

Verify checksums and file readability. Restore only into newly created, isolated targets:

```sh
docker compose exec ctfd-postgres sh -c 'createdb -U "$POSTGRES_USER" ctfd_restore_test'
docker compose exec -T ctfd-postgres sh -c 'pg_restore -U "$POSTGRES_USER" -d ctfd_restore_test' < "$HOME/ctfd-postgres.dump"
docker volume create ctfd-uploads-restore-test-20261201
docker run --rm --mount type=volume,source=ctfd-uploads-restore-test-20261201,target=/uploads --mount type=bind,source="$HOME/ctfd-uploads.tar.gz",target=/backup.tar.gz,readonly alpine:3.21 sh -c 'tar -xzf /backup.tar.gz -C /uploads'
```

Verify CTFd can read the restored configuration, users, challenges, and files before approving migration. Never use restore commands with `--clean` against the existing database, mount the original volumes read-write for a test restore, or remove/replace the original volumes. The backup and restore procedure has been documented but not executed against the existing CTFd data.

## API outline

Base path: `/api/v1`

| Method | Endpoint | Purpose |
| --- | --- | --- |
| GET | `/auth/csrf` | Issue/rotate a CSRF token |
| POST | `/auth/register` | Accept registration without disclosing identifier conflicts; create profile and schedule verification email |
| GET | `/ctfd/teams` | List active TechGaule teams the signed-in user may select for CTFd |
| POST | `/ctfd/handoff` | Create a 60-second, one-time SSO grant; returns a fixed CTFd form-post URL and token |
| POST | `/ctfd/sso/consume` | CTFd-plugin-only grant consumption, authenticated by the private integration secret |
| POST | `/ctfd/sso/link` | CTFd-plugin-only stable mapping of CTFd user/team numeric IDs |
| POST | `/ctfd/sso/status` | CTFd-plugin-only live user, email-verification, and team-membership check |
| GET | `/ctfd/challenges` | Read the current user's visible CTFd challenges, with search, category/difficulty filters, and pagination |
| GET | `/ctfd/challenges/{challenge_id}` | Read CTFd-owned challenge details, files, hint state, and user-specific solve state |
| POST | `/ctfd/challenges/attempt` | Submit a flag to CTFd for the mapped user/team |
| POST | `/ctfd/challenges/{challenge_id}/hints/{hint_id}/unlock` | Ask CTFd to unlock and charge for a hint |
| GET | `/ctfd/challenges/{challenge_id}/files/{file_index}` | Re-authorize and proxy a CTFd-signed attachment without returning its signed URL |

## Milestone 3 dashboard data

The authenticated dashboard reads real learning enrollments and progress from PostgreSQL. Learning paths and modules are seeded migration data, not fabricated dashboard statistics. The M5B challenge workspace reads per-challenge values and user-specific solve state from CTFd; aggregate challenge statistics and rankings are not part of the dashboard.

Milestone 3 tables:

- `learning_paths` and `learning_modules`
- `learning_enrollments` and `learning_progress`
- `user_activity`
- `notifications`

All dashboard records are ownership-scoped. Activity and notification endpoints derive the user from the verified session and never accept user IDs for cross-user access. Avatar files are stored outside executable application directories and exposed only through an authenticated avatar route.

Learning progress updates are monotonic: completed modules cannot be marked incomplete, and updates require the module to remain published and belong to the enrolled path. Avatar retrieval is bound to the requesting user's profile record, and old avatar files are removed after a successful replacement transaction. Compose persists avatar files in a named volume.
| POST | `/auth/login` | Verify credentials and start a database-backed session |
| POST | `/auth/logout` | Revoke current session |
| GET | `/auth/me` | Read current account/profile |
| PATCH | `/auth/me` | Update allowed profile fields only |
| POST | `/auth/verify-email` | Consume a one-time email verification token |
| POST | `/auth/resend-verification` | Request verification email (generic response) |
| POST | `/auth/forgot-password` | Request reset email (generic response) |
| POST | `/auth/reset-password` | Consume reset token and revoke all sessions |
| POST | `/auth/change-password` | Verify current password, rotate session |
| GET | `/users/me/dashboard` | Read protected dashboard summary |
| GET/POST | `/organizations` | List memberships / create an organization as its owner |
| GET | `/organizations/{organization_id}` | Read an organization only when a member |
| PATCH/DELETE | `/organizations/{organization_id}` | Update or archive an organization as an owner/admin |
| POST | `/organizations/{organization_id}/invitations` | Issue an email-bound, expiring organization invitation |
| POST | `/invitations/accept` / `/invitations/reject` | Accept or reject an organization invitation |
| POST | `/organizations/{organization_id}/join-requests` | Request to join a public organization |
| PATCH | `/organizations/{organization_id}/join-requests/{request_id}` | Review a pending request as an organization manager |
| GET/POST | `/organizations/{organization_id}/teams` | List teams / create one with an initial captain |
| GET/PATCH/DELETE | `/teams/{team_id}` | View, update, or archive a team |
| POST | `/teams/{team_id}/join` | Join a public team as an organization member |
| GET/POST | `/teams/{team_id}/invitations` | List pending invitations / issue an email-bound invitation |
| DELETE | `/teams/{team_id}/invitations/{invitation_id}` | Revoke a pending team invitation |
| POST | `/team-invitations/accept` / `/team-invitations/reject` | Accept or reject a team invitation |
| PATCH | `/teams/{team_id}/members/{member_id}` | Update membership or transfer captaincy |

Interactive API documentation is available at `/docs` in a running development API.

## Milestone 4 — Organization and team management

The lifecycle migration extends existing organization and team tables without recreating them. It adds public/private visibility, archival, member status/history, join requests, invitation status, team size limits, and organization activity records. Membership removal is soft-state so historical records remain; a removed user must explicitly rejoin. A user may belong to multiple teams in one organization. Organization and team invitation tokens are random, stored as digests, bound to verified email ownership, expire after seven days, and cannot be accepted more than once. In development without SMTP, the API returns the invitation token for local workflow testing only.

Platform roles are never inferred from an organization or team role. Only the API assigns team captaincy or organization roles, and the current team captain or an organization manager controls team operations. Organization membership removal also removes that user's active team memberships; captaincy must be transferred before a captain can leave or be removed.

## Milestone 5 — Shared CTFd integration

The browser obtains a short-lived grant from FastAPI and submits it in an HTTPS form POST body to the fixed CTFd plugin endpoint. The token is random, stored only as a SHA-256 digest, expires after 60 seconds by default (configurable up to five minutes), and is consumed with one conditional database update. It is never placed in a URL, browser storage, or a redirect parameter. CTFd calls the internal FastAPI consume/link/status endpoints using a distinct integration secret; those endpoints do not accept browser authentication. CTFd creates accounts only from the verified TechGaule handoff, rejects an existing email collision instead of auto-linking, and uses the stable TechGaule mapping ID as CTFd's integer `oauth_id`.

The plugin forces CTFd's global user mode to teams. The first CTFd login assigns the CTFd account to either an individual practice team or an active TechGaule team. A TechGaule team captain must complete the initial CTFd login before other members can use that team; this also makes the initial CTFd captain match the TechGaule captain. Later captaincy changes synchronize to CTFd on the next authenticated request; if the new captain has not linked an account, CTFd team-management privileges are temporarily cleared until they sign in.

A CTFd account cannot self-switch teams after the first association because CTFd solves and scores are team-scoped; changed membership is denied by the live status check and requires administrator review/reconciliation. Archived teams, removed/suspended memberships, disabled accounts, and unverified accounts lose CTFd access. Account and team mapping/link/SSO events are recorded in TechGaule audit logs.

This deployment intentionally runs one shared CTFd instance for practice and one global event. CTFd competition timing, registration, and scoreboard configuration are instance-wide; organization-private competitions and multiple independently isolated events are not supported. Do not use shared CTFd team membership as an organization privacy boundary.

CTFd's first-run admin is managed separately in CTFd. Self-registration is disabled by the plugin, and non-admin CTFd sessions without a valid TechGaule mapping are rejected. Keep the integration secret distinct from both database passwords and the CTFd `SECRET_KEY`; production must route the browser to CTFd over HTTPS and keep the API plugin endpoints on a private trusted network.

The CTFd plugin only accepts the Compose-internal API URL `http://api:8000/api/v1/ctfd/sso`, uses a three-second timeout, and refuses HTTP redirects so the integration key cannot be forwarded to another host. Changing the internal service address requires an explicit code/configuration review rather than an arbitrary URL override.

### Milestone 5B — challenge workspace boundary

The authenticated FastAPI routes derive the CTFd user and team IDs from the caller's active `CtfdUserMapping` and `CtfdTeamMapping`; requests do not accept client-supplied identity or score values. The plugin requires the integration secret, confirms that the CTFd account's stable `oauth_id` and team match that server-resolved mapping, then invokes CTFd 3.8.9's own user-scoped challenge, attempt, hint, and detail APIs in that account's session. No CTFd administrator API token is used. CTFd continues to decide challenge visibility, prerequisites, attempt/rate limits, team-scoped solve state, hint eligibility/cost, and scoring. Removed or suspended TechGaule identities are rejected by the plugin's live status check.

The API calls only the fixed internal CTFd origin `http://ctfd:8000`; user-controlled URLs are not accepted. The API and plugin use explicit timeouts, do not follow redirects, and return generic service errors instead of upstream response bodies. Attachment downloads are streamed in 64 KiB chunks and capped at 50 MiB and 60 seconds, with a five-second upstream read timeout. Flag values are sent only in the POST body. The plugin redacts CTFd's challenge-attempt log field; CTFd still stores submissions in its own submission records as required by its challenge engine. Descriptions are emitted as plain response strings and rendered as React text, never raw HTML.

CTFd's signed attachment URL stays between the API and CTFd: the API verifies the caller's current identity/membership, obtains a fresh challenge detail, validates the relative `/files/` path, and streams the file through the authenticated route. The browser receives a file index and filename, not the CTFd capability token. Difficulty is not a standard CTFd 3.8.9 property; it is displayed only from an explicit custom `difficulty` field or a `difficulty:` tag using `beginner`, `easy`, `medium`, `hard`, or `expert`. No value is fabricated when metadata is absent.

M5B development checks pass: the complete backend suite reports 54 passed using SQLite; 13 identity-plugin unit tests pass in the pinned CTFd 3.8.9 image with internal API calls mocked; frontend lint, TypeScript, and production build pass. These are automated/unit checks, not a live CTFd integration. The workspace is development complete but not live-validated; it is built for the existing shared practice instance/global event only and does not create challenge data, organization-private events, or a separate score database. Live attachment and hint behavior, complete stack startup, and browser-based authentication remain unverified.

## Deliberate milestone boundaries

This milestone establishes identity and data boundaries; it is not the complete platform. CTFd owns challenge, submission, solve, scoring, and global event data; TechGaule does not yet expose aggregate challenge statistics in its dashboard or provide organization-private events. Avatar malware scanning and production object storage are not implemented. CTFd PostgreSQL compatibility, clean-database migration, full Compose startup, CTFd SSO end-to-end, persistence/restart behavior, and PostgreSQL API integration remain to be verified.

Production deployment still requires organization-specific secrets, SMTP, HTTPS termination, backups/restore drills, monitoring, privacy/terms review, and a PostgreSQL-backed CI/integration run. Development authentication cannot deliver mail unless SMTP is configured.

Backend tests default to isolated in-memory SQLite. Setting `TEST_DATABASE_URL` runs the API integration tests against PostgreSQL inside a randomly named schema and drops that schema after the tests; only set it to a dedicated disposable database.
