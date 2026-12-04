# Production deployment configuration

This guide covers the production environment contract enforced by the API and
CTFd plugin. Passing startup validation is not a production-readiness approval;
staging and live verification are still required.

## Required configuration

Set `ENVIRONMENT=production` and `COOKIE_SECURE=true`. Configure
`FRONTEND_ORIGIN`, every comma-separated `ALLOWED_ORIGINS` entry,
`CTFD_PUBLIC_URL`, and `CTFD_RETURN_URL` as HTTPS origins. Origins must not
include credentials, paths, query strings, or fragments. The API accepts the
Compose hostname `http://ctfd:8000` or a private Render hostname and port
provided by the Render Blueprint; it rejects dotted/public hostnames.

The API requires:

- `DATABASE_URL` using `postgresql+psycopg`, with a strong username password.
  Render's PostgreSQL URL is normalized from `postgresql://` automatically.
- Independently generated `SECRET_KEY`, `CTFD_INTEGRATION_SECRET`,
  `CTFD_ADMIN_TOKEN`, and `CHALLENGE_FLAG_ENCRYPTION_KEY`.
- A valid Fernet key for `CHALLENGE_FLAG_ENCRYPTION_KEY`.
- `SMTP_HOST`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `SMTP_FROM_EMAIL`, and a
  valid `SMTP_PORT`.

The CTFd service independently requires its own `SECRET_KEY` and PostgreSQL
`DATABASE_URL` password, distinct from its TechGaule integration secret. Its
`TECHGAULE_INTEGRATION_SECRET` must match the API's
`CTFD_INTEGRATION_SECRET`. Use `CTFD_ADMIN_TOKEN` only for server-side API
access. Do not pass CTFd credentials or any secrets through frontend
`NEXT_PUBLIC_*` variables.

## Render Blueprint

The repository's `render.yaml` describes the Next.js web service, FastAPI API,
CTFd service, two PostgreSQL databases, a Redis-compatible Key Value service
for CTFd, and persistent upload storage. It uses paid Render plans so the
databases and uploaded files are not ephemeral. Review Render's current plan
prices before applying the Blueprint.

1. Push the repository to GitHub and connect `techgaule/techgaule` to Render.
2. In Render, create a new Blueprint from the repository's `main` branch and
   select `render.yaml`.
3. During initial setup, provide the five SMTP values requested by the
   Blueprint. Keep the SMTP password and all generated secrets in Render.
4. Apply the Blueprint and wait for PostgreSQL, Key Value, API, CTFd, and web
   services to finish deploying. The API migrations run as its container
   starts.
5. In Cloudflare DNS, create CNAME records for `@` →
   `techgaule-web.onrender.com`, `api` → `techgaule-api.onrender.com`,
   `ctf` → `techgaule-ctfd.onrender.com`, and `www` →
   `techgaule-web.onrender.com`. Set each to **DNS only** during Render's
   certificate verification. Remove conflicting `AAAA` records for these
   hostnames, but leave email-related MX/TXT records intact. Set Cloudflare's
   SSL/TLS mode to **Full**. In Render, add or verify `techgauch.tech`,
   `api.techgauch.tech`, and `ctf.techgauch.tech` on their matching services.
   Render redirects `www.techgauch.tech` to the apex when the root domain is
   configured. Wait until Render reports valid certificates.
6. Finish the CTFd first-run administrator setup. Create a CTFd API token and
   replace the generated `CTFD_ADMIN_TOKEN` value on the API service with that
   token. CTFd statistics and challenge publishing depend on this step.
7. Register a TechGaule user and verify its email. Grant the first platform
   administrator using the operator-only bootstrap command described below,
   then remove the temporary bootstrap token.
8. Verify email delivery, CTFd SSO, learning progress, challenge uploads,
   backups, and database restore before inviting users.

The Blueprint pins CTFd's PostgreSQL database to version 17, matching the
existing Compose configuration. The repository still marks CTFd/PostgreSQL
compatibility as unverified; complete a staging deployment and exercise CTFd
installation, upgrades, and SSO before treating this deployment as production
ready. The custom-domain frontend and API are sibling subdomains of
`techgauch.tech`, so the browser's `SameSite=Lax` authentication cookies stay
same-site. If you use different domain names, update `NEXT_PUBLIC_API_URL`,
`NEXT_PUBLIC_CTFD_URL`, `FRONTEND_ORIGIN`, `ALLOWED_ORIGINS`, `CTFD_PUBLIC_URL`,
and `TECHGAULE_RETURN_URL` together.

## Generating and managing secrets

Generate a new random value for each application signing key, integration
secret, and database password. For example, generate a URL-safe 256-bit value
with:

```sh
python -c "import secrets; print(secrets.token_hex(32))"
```

Generate the flag-encryption key with:

```sh
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

Obtain a dedicated, high-entropy CTFd API token for `CTFD_ADMIN_TOKEN`; do not
reuse another credential. Keep values in the deployment secret manager, not in
source control or logs. URL-safe database passwords simplify connection URL
configuration; otherwise, percent-encode reserved characters in the URL.
Plan signing-key rotation carefully because changing the flag-encryption key
without re-encrypting stored flags makes existing encrypted flags unreadable.

Startup validation rejects recognized placeholder strings, weak character
distributions, and reused secrets without printing their values. These checks
are practical strength heuristics: they cannot prove that a value was created
with a cryptographically secure random-number generator. SMTP uses the
platform's default TLS certificate verification for STARTTLS or SMTP-over-SSL;
do not disable verification. Authentication cookies remain Secure, HttpOnly,
SameSite=Lax, and host-only, and CSRF validation remains enabled.

Before production, separately verify HTTPS termination, email delivery, live
CTFd integration, PostgreSQL compatibility, backups and restoration, monitoring,
and operational incident procedures.

## Account email, sessions, and legal pages

Registration verification and password-reset email use the API's
`SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `SMTP_FROM_EMAIL`,
and `SMTP_USE_TLS` environment settings. The sender uses verified STARTTLS or
SMTP-over-SSL with the system trust store. Keep these values server-side; never
put mail credentials or tokens in frontend variables or logs. Registration,
verification resend, and reset requests use per-account and per-client
one-hour limits. Responses stay generic even when requests are suppressed.
Automated tests use a mocked sender and mock SMTP transports. They prove the
configured TLS transport selection and safe error handling, not real provider
delivery; verify delivery and failure monitoring in an approved staging
environment.

Users can list their own active sessions, revoke one session (including the
current session), or revoke all other active sessions from profile settings.
Revocation mutations require CSRF validation and create audit events. The UI
shows session start and expiry only; the database does not record device or
location details. Password reset still invalidates all sessions, while a
password change rotates the current session and revokes others.

The `/terms` and `/privacy` pages are explicitly drafts. They are not approved
legal documents and do not establish a legal entity, address, governing law,
retention period, privacy guarantee, or regulatory-compliance claim. Obtain
legal review and define the actual provider list, retention policy, privacy
request/account-closure process, and published contact channel before launch.

## Initial platform administrator

The database migration creates the platform roles and permissions but does not
create an administrator account. First, register a normal TechGaule account and
complete email verification. Then generate a separate, temporary token with:

```sh
python -c "import secrets; print(secrets.token_urlsafe(32))"
```

Provide it as `ADMIN_BOOTSTRAP_TOKEN` to the API's server-side runtime through
the deployment secret manager. With the API environment and database
configuration available, run the operator command from the backend environment:

```sh
python -m app.bootstrap_admin --email verified-admin@example.com
```

The command prompts for the token without echoing it or placing it in shell
history or process arguments. It accepts only an existing active, verified
account. The token must be at least 43 bytes and must not match known
placeholders or the other configured application secrets. The grant and its
`platform.admin_bootstrap_completed` audit event are committed atomically; the
audit record contains the target account ID, never the token.

Bootstrap is permanently consumed after the first successful grant, including
if that administrator is later removed. It also refuses to run if any account
already has the `platform.admin` permission. Remove `ADMIN_BOOTSTRAP_TOKEN`
from the runtime secret configuration immediately after success. Do not expose
the token to the frontend or add a public bootstrap endpoint. If the
administrator account is lost, use a separately approved, audited operator
recovery procedure with a verified database backup; this workflow intentionally
does not provide a public reset or re-bootstrap path.
