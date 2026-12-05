# CTFd pre-launch smoke checklist

Run this checklist against a production-like **staging** deployment with dedicated test
accounts and challenges. Do not create test accounts, submit flags, upload files, or change
challenge visibility on production. Record the deployment, build, tester, date, and evidence
for every check. Never include API tokens, integration secrets, flags, or personal data in
the evidence.

## Current read-only evidence

- On 2026-12-05, `https://techgaule.tech`, `/privacy`, and `/terms` returned HTTP 200 to
  unauthenticated GET requests.
- Authenticated user/team mapping, token permissions, solve-to-score latency, attachment
  behavior against live CTFd, and upstream timeout behavior have **not** been verified
  against a live staging CTFd deployment in this environment.
- Public-read checks are not a launch approval. The legal pages remain marked as drafts
  pending operator and legal review.

## 1. Fresh identity and team mapping

- [ ] Register and verify a new staging learner using the normal TechGaule registration flow.
- [ ] Start CTF practice and confirm one CTFd user is linked to the TechGaule subject.
- [ ] Confirm an individual learner receives or is assigned to their expected solo CTFd team.
- [ ] Repeat sign-in and handoff; confirm the same CTFd user/team mapping is reused, not duplicated.
- [ ] Create a second staging learner; confirm it maps to a distinct user and solo team.
- [ ] If team practice is enabled, verify an active member maps to the selected team and a removed
  member cannot continue using that mapping.
- [ ] Verify mappings using the protected operator view or database; do not expose identifiers
  or credentials in browser-visible responses.

## 2. CTFd API credentials and permissions

- [ ] Verify the integration secret is identical between API and CTFd plugin configuration,
  at least 32 characters, independently generated, and never present in frontend assets/logs.
- [ ] Verify the CTFd publishing token is server-side only and can perform only the operations
  required by challenge publishing: read/create/update challenges, read/create flags and tags,
  and upload challenge files.
- [ ] Verify a read-only learner session cannot perform challenge administration or change
  challenge visibility.
- [ ] Verify missing, invalid, expired, or insufficient credentials return a safe error and do
  not mark a challenge as published.
- [ ] Rotate the staging token and integration secret once; confirm updated credentials work
  and old credentials fail. Never record the credential values.

## 3. Solve, score, hint, and cache behavior

- [ ] Publish a disposable, hidden-until-ready staging challenge through the reviewer and
  challenge-manager flow.
- [ ] Confirm a nonconforming flag is rejected before it reaches CTFd; confirm valid syntax
  is `TechGaule{...}`.
- [ ] Submit an incorrect flag six times in a minute for one learner/challenge. Confirm the
  first five reach CTFd and the sixth is rate-limited by FastAPI; then confirm another challenge
  has an independent limit.
- [ ] Submit the correct flag and confirm CTFd records exactly one solve for the mapped account
  (team-scoped in team mode). Repeat it and confirm no duplicate solve or points.
- [ ] Unlock hints in order, verify the next hint is denied before earlier hints are unlocked,
  and confirm CTFd applies each hint cost exactly once.
- [ ] Confirm personal dashboard score and rank match CTFd after solves and hint deductions.
- [ ] Measure time from accepted solve to updated dashboard score; record the observed latency.
  FastAPI invalidates its personal-statistics cache on a confirmed correct attempt.
- [ ] Confirm an unsolved team receives HTTP 403 for walkthrough access; after a valid solve,
  confirm only the matching team can read the published walkthrough.

## 4. File isolation and delivery

- [ ] Upload an allowed test `.zip`, `.pcap`, and supported binary; confirm extension, content,
  per-file size, and aggregate-size validation.
- [ ] Confirm unsupported extensions, mismatched file signatures, traversal filenames, and
  over-limit files are rejected.
- [ ] Download each published attachment through the authenticated TechGaule API. Confirm
  `Content-Disposition: attachment`, `X-Content-Type-Options: nosniff`, no signed CTFd URL in
  the response, and the configured download-size cap.
- [ ] Confirm files are stored and delivered by the CTFd service, separate from the frontend
  origin, and are never served inline from the TechGaule website origin.

## 5. CTFd outage and recovery behavior

- [ ] In staging only, make CTFd unavailable or inject a controlled timeout for challenge
  catalogue, detail, attempt, hint, statistics, and attachment requests.
- [ ] Confirm requests return safe 503/504 responses, do not report a false solve/score, and do
  not expose submitted flags, signed file capabilities, upstream error bodies, or secrets.
- [ ] Restore CTFd and confirm requests recover without duplicate solves, duplicate publishes,
  or inconsistent challenge visibility.
- [ ] Confirm a publishing timeout enters the existing reconciliation state and cannot trigger
  a second create until the first outcome is reconciled.

## 6. Release evidence

- [ ] Apply migrations to a fresh staging database and verify the current Alembic head.
- [ ] Run backend, CTFd plugin, frontend lint/type/build, and focused file/authorization tests.
- [ ] Attach redacted request IDs, timestamps, status codes, and score-latency measurements to
  the release record.
- [ ] Obtain operator approval for production credentials, monitoring, backups, rollback, and
  incident contacts.
- [ ] Obtain legal/operator approval and replace draft notices on the Rules of Engagement,
  Privacy Policy, and Terms of Service before public registration.
