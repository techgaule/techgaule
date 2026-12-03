# Modular migration checklist

This checklist tracks the approved incremental migration. Physical moves are
deferred until the owning boundary has regression coverage and its runtime
entry points can remain compatible.

## Status

- [x] Repository audit and current-to-proposed mapping approved.
- [x] Add a response-contract regression assertion before extracting the shared user presenter.
- [x] Extract user response presentation from the auth route into an API-level shared presenter; retain the existing response schema and route behavior.
- [x] **Stage 2 complete:** establish frontend shared API transport, reusable contracts, and downward-only dependency lint rules without changing App Router URLs.
- [x] Move the single frontend API client to `src/shared/api/client.ts`; retain `src/lib/api.ts` as a compatibility re-export.
- [x] Add zero-dependency frontend transport contract tests with Node's built-in test runner.
- [x] Centralize shared identity/list/dashboard contracts and Academy, Community, CTF, and session response types.
- [x] Stage gates: backend suite (109 passed), frontend lint, TypeScript check, and production build all pass.
- [ ] Keep all future modules without implemented functionality unscaffolded.
- [ ] **In progress:** migrate feature UI components behind stable App Router adapters one feature at a time; do not move until component dependencies and route behavior are covered.

## Stage 3 — Backend module boundaries

### Proposed target

```text
backend/app/
	main.py                         # composition root; stable app.main:app entry point
	api/routes/                     # compatibility routers and unchanged public API paths
	modules/
		identity/                     # authentication, profile, sessions, bootstrap
		academy/                      # learning queries, enrollment and progress services
		community/                    # organization/team services and scoped policy
		ctf/                          # CTFd bridge, challenges, authoring and statistics
	security/                       # session, CSRF and platform authorization primitives
	infrastructure/                 # database/session, email transport, worker/runtime wiring
	models.py                       # centralized ORM metadata registry during migration
	schemas.py                      # centralized API contract registry during migration
```

### Dependency and compatibility impact

- [x] Inspection found no route-to-route import after Stage 1 and no current import cycle in the app import graph.
- [x] Existing `main.py` router registration, `app.main:app`, backend Docker copy paths, Alembic environment, and single `Base.metadata` remain compatibility constraints.
- [x] Existing `/api/v1` router modules remain in place as compatibility adapters during initial service extraction; no route, HTTP method, request/response format, or auth/CSRF behavior is to change.
- [x] Identify current cross-feature ORM access: `/users/me/dashboard` reads Community roles and Academy progress; CTF SSO/status paths read Identity and Community membership/mapping tables.
- [x] Identify duplicated expiry helpers: auth token expiry and Community invitation expiry each normalize/compare UTC timestamps in their route modules; defer consolidation until a shared time utility has focused compatibility tests.
- [x] Identify remaining CTF coupling: `ctfd.py` directly coordinates Identity mappings, Community memberships, permissions, and CTFd clients; split behind service interfaces only with SSO and authorization regression tests.
- [x] Identify security ownership leak: `app.dependencies.require_organization_role` is Community-specific and has no current callers; move its ownership out of generic dependencies without changing active endpoint behavior.
- [x] Keep `models.py` and `schemas.py` centralized until Alembic metadata loading and all route contracts can be migrated safely; no migration or schema split in this stage.
- [x] Add Academy service functions for learning queries, enrollment, progress, and dashboard counts while keeping current route adapters.
- [x] Expose Community dashboard-role lookup as a service interface; remove direct Community ORM access from the user dashboard handler.
- [x] Move the unused organization-specific role dependency into Community ownership; generic dependencies remain feature-independent.
- [x] Add static dependency regression tests for route-to-route, security/infrastructure-to-feature, and feature-to-feature imports.
- [x] Focused Identity, Academy, Community, and import-boundary tests passed (12 tests).
- [x] Full backend suite passed (112 tests); Alembic still reports one head (`b72e1fa4c5d6`).
- [x] Frontend lint, TypeScript, and production build passed; all App Router routes remain present.
- [ ] **Deferred:** move feature routers, ORM models, or Pydantic schemas; their current direct database access and migration registration require separate focused plans and regression coverage.
- [ ] **Deferred:** split the large CTF router and `users.py`; preserve the SSO flow and mixed account endpoints while first extracting the lower-risk Academy slice.

### Current backend mapping

| Current path | Target owner | Compatibility/impact notes |
| --- | --- | --- |
| `backend/app/api/routes/auth.py`, `bootstrap_admin.py`, `services/admin_bootstrap.py` | `modules/identity` | **Partial:** response presenter moved to the module; auth routes and operator bootstrap remain at current paths. Auth URL contract, opaque sessions, email flows and bootstrap stay unchanged. |
| Learning endpoints in `backend/app/api/routes/users.py`, learning tables in `models.py`, and `test_learning_dashboard.py` | `modules/academy` service with existing user-router adapters | **Partial:** learning queries, enrollment, progress and dashboard counts extracted; route paths and response serialization remain equivalent. Models remain centralized. |
| Organization/team routes and tables in `organizations.py` and `models.py`; `test_authorization.py` | `modules/community` | **Partial:** dashboard role lookup and organization role policy now have Community ownership. Organization/team route implementation remains centralized; preserve role scope, membership checks and invitation transitions. |
| `ctfd.py`, `challenge_management.py`, CTFd integration/publisher/statistics services, and mappings in `models.py` | `modules/ctf` | **Deferred:** broad route directly coordinates Identity, Community, mappings, and CTFd clients. Extract behind tested interfaces in a later focused stage; keep CTFd separate, fixed internal origin, SSO credentials and database ownership. |
| `config.py`, `db.py`, `email.py`, `worker.py` | `infrastructure` | Keep runtime settings and database/session construction independent of feature modules. |
| `dependencies.py`, `security.py` | `security` | Keep shared auth/CSRF primitives feature-independent; move unused Community policy to its owner. |
| `models.py`, `schemas.py`, `migrations/**` | centralized persistence/contracts during transition | One TechGaule schema and one Alembic chain; no physical migration move in this stage. |

## File-level mapping

| Current file or group | Target owner/location | Migration notes/status |
| --- | --- | --- |
| `src/app/**/page.tsx` | `apps/web/src/app/**` route adapters | Preserve every current URL; move feature UI behind adapters incrementally. |
| `src/components/ui/**`, `src/components/layout/**`, `src/components/markdown/**`, `src/app/globals.css` | `src/shared/web/ui`, `src/shared/web/layout`, `src/shared/web/markdown`, `src/shared/web/styles` | Component moves remain deferred until their imports are mapped. Preserve existing design tokens. `globals.css` has a pre-existing worktree edit and was not changed. |
| `src/shared/api/client.ts`, `src/shared/api/contracts.ts` | `src/shared/api` | **Completed:** one API/CSRF client plus shared response types. All current consumers import the shared path. |
| `src/lib/api.ts` | Compatibility façade for `src/shared/api` | **Completed:** re-exports the shared client and shared response types; no second implementation. |
| `src/security/contracts.ts` | `src/security` | **Completed:** active session response type. |
| `src/modules/academy/contracts.ts` | `src/modules/academy` | **Completed:** learning path/enrollment response types. |
| `src/modules/community/contracts.ts` | `src/modules/community` | **Completed:** organization, team, member, invitation, and community dashboard response types. |
| `src/modules/ctf/contracts.ts` | `src/modules/ctf` | **Completed:** challenge, authoring, CTFd handoff, and statistics response types. |
| `src/data/homepage.ts`, `src/components/home/**` | `apps/web` public-site composition; reusable data/UI under `shared/web` only if shared | Homepage-specific presentation is not a product module. |
| Learning sections and `/users/me/learning-*` API behavior in `src/components/auth/Dashboard.tsx` and `backend/app/api/routes/users.py` | `modules/academy` | Separate learning from profile/session UI; preserve existing endpoints during extraction. |
| Account/profile/session sections in `src/components/auth/Dashboard.tsx` | `shared/web/account` and `security` | Keep account/session workflows distinct from Academy and CTF sections. |
| CTF statistics section in `src/components/auth/Dashboard.tsx` | `modules/ctf/web` | Keep statistics presentation with the CTF feature; retain permission-aware API behavior. |
| `src/app/challenges/**`, `src/app/ctf/**`, `src/app/challenge-management/**` | `modules/ctf/web`, with current paths retained as adapters | CTFd remains authoritative for challenge execution, attempts, hints, and scoring. |
| `backend/app/api/routes/ctfd.py`, `challenge_management.py` | `modules/ctf/api` | Preserve `/api/v1/ctfd/**` and `/api/v1/challenge-management/**` contracts. |
| `backend/app/services/ctfd.py`, `ctfd_publisher.py`, `ctfd_statistics.py`, `challenge_content.py` | `modules/ctf/api` integration/content services | Keep player and publisher credentials server-side and CTFd origin fixed. |
| `src/app/organizations/**`, `src/app/teams/**`, `src/app/invitations/**`, `backend/app/api/routes/organizations.py` | `modules/community` | Organization/team authorization and membership lifecycle remain API-enforced. |
| `backend/app/api/routes/auth.py`, `users.py`, `backend/app/dependencies.py`, `security.py` | `security` plus shared API capabilities | Auth handlers own login/session endpoints; shared user presentation is extracted to `backend/app/api/presenters.py`. Split profile/learning routes later with tests. |
| `backend/app/api/presenters.py` | Shared API presentation boundary | **Completed:** no route-to-route import; serializer contract assertion added. |
| `backend/app/models.py`, `schemas.py` | Shared contracts initially; later split by owning module with compatibility exports if needed | Do not move until Alembic metadata imports and API contracts are covered. |
| `backend/migrations/**`, `backend/alembic.ini` | `database/techgaule` | Preserve the single TechGaule migration chain; do not combine it with CTFd or split it by module. |
| `ctfd/**` | `apps/ctfd` | Separate runtime, plugin, credentials, database, Redis, and uploads; preserve SSO contract. |
| `backend/tests/test_auth.py`, `test_learning_dashboard.py`, `test_authorization.py`, `test_ctfd*.py`, `test_challenge_management.py` | `tests/{security,academy,community,ctf}` | Move tests with the implementation only after imports and test configuration are stable. |
| `ctfd/plugins/techgaule_identity/test_identity.py` | `tests/ctfd` or retained plugin-local tests | Run under the pinned CTFd runtime; local collection currently needs CTFd/Flask dependencies. |
| Root `Dockerfile`, `backend/Dockerfile`, `docker-compose.yml`, `.env.example` | `infrastructure/` | Preserve build contexts, service names, environment variables, volumes, health checks, and existing Compose entry point. |
| `docs/**`, `backend/app/bootstrap_admin.py` | `docs/`, `scripts/` only if an operator wrapper is later useful | Keep bootstrap operator-only and secrets server-side. |

## Stage 4 — CTF module decomposition

### Dependency map and proposed boundaries

| Existing endpoints/files | Current responsibility | Proposed CTF owner | Boundary decision |
| --- | --- | --- | --- |
| `GET /ctfd/challenges`, `GET /ctfd/challenges/{id}`, attempt, hint unlock, player file proxy in `api/routes/ctfd.py` | CTFd-backed player operations and response normalization | `modules/ctf/challenges.py` | **Partial, completed this increment:** challenge tags, difficulty and summary validation moved; route orchestration remains. CTFd owns attempts, hints, files, flags, scoring and solves. |
| `GET /ctfd/statistics/me` and `/admin`, `services/ctfd_statistics.py` | Personal/admin CTFd aggregation, response validation, cache and stale fallback | `modules/ctf/statistics.py` | **Completed this increment:** typed identity/client interfaces, validation, aggregation, cache and stale fallback moved; admin authorization uses the shared dependency. |
| `GET /ctfd/teams`, `/handoff`, `/sso/consume`, `/sso/link`, `/sso/status` | SSO grants, mappings, team selection and current membership checks | Future `modules/ctf/identity_bridge.py` | Defer extraction until Identity and Community provide stable DTO/service interfaces; current router directly queries their ORM models. |
| `/challenge-management/**` | Draft authoring/review, encrypted flags, temporary attachments, publish/retry/reconcile/archive | Future `modules/ctf/authoring.py` and `publishing.py` | Keep current route and CTFd publisher APIs intact in this increment; lifecycle has concurrency/reconciliation guarantees requiring a dedicated extraction. |
| CTF categories/tags, flags, attempt validation, points/scoring, hints, solves and CTF event configuration | Owned by the external CTFd engine | No TechGaule duplicate service | TechGaule only translates supported CTFd API data; event/competition management and leaderboards are not implemented. |
| Team creation and membership | `modules/community` | Not a CTF-owned service | CTF owns only its stable team mapping and SSO association, not team management. |

### Stage 4.1 safe extraction

- [x] Add typed CTF identity and upstream-client contracts.
- [x] Extract challenge response normalization and CTF statistics/cache implementation under `modules/ctf`; keep existing route URLs as adapters.
- [x] Replace the duplicate CTF admin permission SQL query with `require_platform_permission("platform.admin")`.
- [x] Keep `app.services.ctfd_statistics` as a compatibility re-export for existing imports.
- [x] Extend architecture tests for route imports, feature imports, cycles, CTFd-only HTTP boundary, and ORM-free CTF transformation services.
- [x] Focused CTF and architecture suite passed (34 tests).
- [ ] **Deferred:** extract SSO/team mapping after explicit Identity/Community interfaces exist; retain current stateful grant and mapping flow meanwhile.
- [ ] **Deferred:** extract challenge authoring/publishing lifecycle and attachment storage as a separate focused increment.
- [ ] **Deferred:** no service for categories, tags, flag validation, scoring, hints, solves, events, or leaderboards because these are CTFd-owned or not implemented locally.
- [x] No model/schema/migration changes in Stage 4.1; preserve the single TechGaule Alembic chain and separate CTFd database.

## Verification gates

- [x] Test strategy: Node built-in tests cover shared-client request sequencing/options, cookies, CSRF, FormData, 204, and error mapping; TypeScript checks consumer/type compatibility; backend tests remain the authority for actual API behavior and payloads.
- [x] Keep contract types compile-time only; no runtime validation dependency or generated schema was introduced.
- [ ] Before each move, add or update tests for the affected behavior and public contract.
- [x] Frontend API contract tests passed (6 tests).
- [x] Frontend ESLint and TypeScript checks passed.
- [x] Production build passed; all existing App Router URLs remain present.
- [x] Previous API stage backend suite passed (109 tests); no backend files changed in Stage 2.
- [x] No migration/configuration files changed in this stage; Alembic upgrade/downgrade checks were not applicable.
- [ ] After future migration/configuration changes, verify Alembic upgrade/downgrade behavior on disposable databases only.
- [ ] Run CTFd plugin tests in the pinned CTFd environment for SSO/plugin changes.
- [ ] Stop and investigate if route output, cookies/CSRF, SSO behavior, migration history, or database ownership changes unexpectedly.