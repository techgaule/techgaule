# TECHGAULE
## Complete Project Book

**Project:** TechGaule  
**Version:** 1.0  
**Document Type:** Project Vision, Product Requirements and Development Plan  
**Initial Market:** Nepal  
**Future Market:** International  
**Slogan:** Gaule ko Soch, Hacker ko Approach.

---

# TABLE OF CONTENTS

1. Project Overview
2. Background and Problem Statement
3. Vision, Mission and Objectives
4. Brand Identity
5. Product Scope
6. Target Audience
7. Platform Structure
8. User Roles and Permissions
9. Website Structure and Pages
10. CTF Learning and Practice System
11. Challenge Categories and Difficulty Levels
12. Challenge Management System
13. Challenge Creator and Review Workflow
14. User Dashboard
15. Scoring and Progress System
16. Technical Architecture
17. Database Design
18. API Design
19. Security Requirements
20. UI/UX Design Guidelines
21. Development Technology Stack
22. Development Roadmap
23. Testing and Quality Assurance
24. Deployment and Infrastructure
25. Business Model and Future Revenue
26. Future Competition Hosting
27. Risks and Mitigation
28. Success Metrics
29. Project Deliverables
30. Future Expansion
31. Initial MVP Acceptance Criteria

---

# 1. PROJECT OVERVIEW

TechGaule is a Nepal-based cybersecurity learning and technology platform designed to help people develop practical cybersecurity knowledge and skills.

The platform will provide structured learning resources, practical cybersecurity labs, Capture The Flag (CTF) challenges, user progress tracking and a community-driven challenge ecosystem.

TechGaule will start with an accessible learning and CTF practice platform. Organized competitions and commercial CTF hosting will be introduced in later development phases.

The primary objective is to make cybersecurity education more practical, interactive and accessible.

## 1.1 Core Product

TechGaule will initially focus on:

- Cybersecurity learning resources.
- Practical cybersecurity exercises.
- Beginner-to-Expert CTF challenges.
- Challenge file downloads.
- Flag submission and validation.
- Progressive hints and solution explanations.
- User profiles and learning progress.
- Community challenge contributions.
- Administrative challenge management.

## 1.2 Product Philosophy

The platform should not simply provide flags for users to find.

It should help users understand:
- What the vulnerability or security concept is.
- Why the issue occurs.
- How to investigate it.
- Which tools can help.
- How to solve the challenge.
- How to apply the knowledge in authorized environments.


---


# 2. BACKGROUND AND PROBLEM STATEMENT

Cybersecurity is an increasingly important field, but beginners often face difficulties finding structured practical learning opportunities.

Common challenges include:

1. Learning resources are spread across different websites.
2. Beginners struggle to identify where to start.
3. Some practical labs require advanced knowledge.
4. Learners may understand theory but lack investigation experience.
5. Students need structured progression.
6. Local communities need accessible cybersecurity practice environments.

TechGaule aims to address these problems through a centralized learning and practice platform.

## 2.1 Proposed Solution

TechGaule will provide a structured environment where users can:

- Register and create an account.
- Select a cybersecurity learning path.
- Explore different security categories.
- Solve practical CTF challenges.
- Download challenge files.
- Use hints when stuck.
- Submit flags.
- Earn points and achievements.
- Track their progress.
- Learn from solution walkthroughs after solving.

---

# 3. VISION, MISSION AND OBJECTIVES

## 3.1 Vision

To become a trusted cybersecurity learning and practical security platform originating from Nepal and serving the global cybersecurity community.

## 3.2 Mission

To make cybersecurity education practical, accessible and community-driven through interactive learning, security challenges and research-oriented activities.

## 3.3 Core Objectives

1. Build a beginner-friendly cybersecurity learning platform.
2. Provide structured CTF challenges.
3. Support practical learning through realistic exercises.
4. Encourage cybersecurity research and ethical problem-solving.
5. Support community-created educational challenges.
6. Develop a strong cybersecurity learning community in Nepal.
7. Expand internationally after establishing a reliable platform.

## 3.4 Core Values

- Ethical cybersecurity.
- Continuous learning.
- Research and innovation.
- Community collaboration.
- Practical knowledge.
- Transparency.
- Responsible disclosure.
- Digital safety.

---

# 4. BRAND IDENTITY

## 4.1 Official Name

TechGaule

## 4.2 Official Slogan

Gaule ko Soch, Hacker ko Approach.

## 4.3 Brand Positioning

TechGaule combines local identity with modern technology and cybersecurity thinking.

It should represent:
- Curiosity.
- Investigation.
- Creativity.
- Technical knowledge.
- Practical problem-solving.
- Ethical hacking.

## 4.4 Visual Identity

Primary color: Green.

Background: White and light off-white.

Text: Dark charcoal.

Secondary colors: Light grey and muted green.

The existing TechGaule logo should be reused across the website, dashboard, documents and social media.

The website must avoid excessive neon effects, unnecessary hacker imagery and overly complicated visual elements.

---

# 5. PRODUCT SCOPE

The development will be divided into two major stages.

## 5.1 Initial Product — Version 1

The first release will focus on learning and individual CTF practice.

Included features:

- Public website.
- User registration and authentication.
- User dashboard.
- Learning resources.
- CTF challenge library.
- Challenge filtering.
- Challenge difficulty levels.
- Challenge file downloads.
- Flag submissions.
- Scoring system.
- Progressive hints.
- Solution walkthroughs.
- User progress tracking.
- Admin challenge management.
- Community challenge submission.
- Challenge review and approval.

## 5.2 Future Product — Version 2 and Beyond

Future features may include:

- Organized TechGaule CTF competitions.
- University and college competitions.
- Organization-hosted competitions.
- Private CTF events.
- Team competitions.
- Subscription plans.
- One-time event hosting payments.
- Organization dashboards.
- Custom branding.
- Competition analytics.
- Certificates.
- International competition support.

These features are not required for the first launch.

---

# 6. TARGET AUDIENCE

Primary users:

1. Students.
2. Cybersecurity beginners.
3. Ethical hacking learners.
4. Networking students.
5. Digital forensics learners.
6. Security researchers.
7. CTF enthusiasts.
8. Cybersecurity professionals.

Initial market: Nepal.

Future market: International cybersecurity learners and organizations.

---

# 7. PLATFORM STRUCTURE

TechGaule will initially have the following major modules.

## 7.1 Public Website

Purpose:
Introduce TechGaule and provide access to learning resources and challenges.

## 7.2 Learning Module

Purpose:
Provide structured cybersecurity learning content.

## 7.3 CTF Practice Module

Purpose:
Provide practical challenges and flag validation.

## 7.4 Challenge Management Module

Purpose:
Allow authorized administrators and creators to create and manage challenges.

## 7.5 User Management Module

Purpose:
Manage user profiles, permissions, accounts and progress.

## 7.6 Administration Module

Purpose:
Manage the platform, content, users and challenge approval.

---

# 8. USER ROLES AND PERMISSIONS

The system will implement role-based access control (RBAC).

## 8.1 Guest

Permissions:
- View public website.
- Browse public learning information.
- View public challenge descriptions where allowed.
- Register an account.

## 8.2 Registered User

Permissions:
- Access challenges.
- Download public challenge files.
- Submit flags.
- Use available hints.
- View personal progress.
- Earn achievements.

## 8.3 Challenge Creator

Permissions:
- Create challenges.
- Upload challenge files.
- Add descriptions.
- Add expected flags.
- Add hints.
- Add solution walkthroughs.
- Submit challenges for review.
- View review feedback.

Challenge creators cannot directly publish challenges unless separately authorized.

## 8.4 Reviewer

Permissions:
- Review submitted challenges.
- Test challenge files.
- Verify flags.
- Check challenge difficulty.
- Review hints and solutions.
- Approve or reject submissions.
- Provide feedback.

## 8.5 Challenge Manager

Permissions:
- Create and edit challenges.
- Manage categories.
- Review submissions.
- Publish or unpublish challenges.
- Manage challenge metadata.

## 8.6 Platform Administrator

Permissions:
- Full platform administration.
- User management.
- Role management.
- Challenge management.
- Platform configuration.
- Security monitoring.
- Audit log access.

Important: Permissions must be enforced by the backend, not just hidden in the frontend.

---

# 9. WEBSITE STRUCTURE AND PAGES

## 9.1 Public Navigation

Main navigation:

- Home
- Learn
- Labs
- CTF Practice
- Community
- About
- Sign In
- Get Started

## 9.2 Homepage

The homepage should contain:

1. Hero section.
2. Introduction to TechGaule.
3. Learning paths.
4. Featured challenges.
5. Cybersecurity categories.
6. Learning statistics.
7. Community introduction.
8. Footer.

Suggested hero heading:

"Learn. Practice. Think Like a Defender."

Supporting description:

"Build real cybersecurity skills through guided learning, hands-on labs and practical CTF challenges."

Primary button: Start Learning.

Secondary button: Explore Challenges.

## 9.3 Learning Page

Features:
- Learning paths.
- Beginner tutorials.
- Topic categories.
- Learning progress.
- Recommended lessons.

## 9.4 CTF Practice Page

Features:
- Challenge list.
- Search.
- Category filters.
- Difficulty filters.
- Point values.
- Completion status.
- Challenge details.

## 9.5 Challenge Details Page

Each challenge should provide:

- Challenge title.
- Category.
- Difficulty.
- Points.
- Description.
- Downloadable files.
- Hints.
- Flag submission box.
- Completion status.

The solution should remain locked until successful completion, unless the challenge owner explicitly configures another learning mode.

## 9.6 User Dashboard

Features:
- Welcome message.
- Total points.
- Completed challenges.
- Current learning level.
- Recent activity.
- Recommended challenges.
- Achievements.
- Learning progress.

## 9.7 Admin Dashboard

Features:
- Platform statistics.
- Challenge management.
- User management.
- Creator submissions.
- Review queue.
- Categories.
- Reports.
- Audit logs.

---

# 10. CTF LEARNING AND PRACTICE SYSTEM

The CTF module is one of the main components of TechGaule.

Users should be able to begin at a basic level and gradually progress.

## 10.1 Challenge Difficulty Levels

### Level 1 — Beginner

For users with little or no cybersecurity experience.

Example topics:
- Basic Linux commands.
- Simple Base64 decoding.
- Basic networking.
- File inspection.
- Simple metadata analysis.
- Basic encoding.

### Level 2 — Easy

For users with basic technical knowledge.

Example topics:
- Simple HTTP requests.
- Basic web security.
- Caesar cipher.
- Packet inspection.
- File signatures.
- Linux permissions.

### Level 3 — Medium

For users with practical cybersecurity knowledge.

Example topics:
- SQL injection labs.
- Web authentication weaknesses.
- Network traffic investigation.
- Memory analysis.
- Basic reverse engineering.
- More complex cryptography.

### Level 4 — Hard

For experienced learners.

Example topics:
- Advanced web exploitation.
- Binary exploitation.
- Advanced cryptographic problems.
- Malware analysis.
- Complex forensic investigations.

### Level 5 — Expert

For advanced security researchers.

Example topics:
- Exploit development.
- Complex reverse engineering.
- Multi-stage vulnerabilities.
- Advanced malware analysis.
- Chained exploitation scenarios.

Difficulty should be assigned based on actual testing, not merely the creator's opinion.

## 10.2 CTF Categories

The initial categories will be:

1. Web Security.
2. Cryptography.
3. Networking.
4. Digital Forensics.
5. Linux and System.
6. Reverse Engineering.
7. Pwn.
8. Miscellaneous.

Additional categories can be added later.

---

# 11. CHALLENGE MANAGEMENT SYSTEM

The Challenge Management System will allow authorized users to create and manage CTF challenges.

## 11.1 Challenge Creation Form

Fields:

- Challenge title.
- Challenge description.
- Category.
- Difficulty.
- Points.
- Estimated completion time.
- Flag format.
- Expected flag.
- Challenge files.
- Hints.
- Solution.
- Creator.
- Status.

## 11.2 Challenge Status

Supported statuses:

- Draft.
- Pending Review.
- Under Review.
- Approved.
- Published.
- Rejected.
- Archived.

## 11.3 Challenge File Upload

Supported file types should depend on the challenge category.

Examples:
- TXT.
- ZIP.
- PDF.
- PCAP.
- PCAPNG.
- PNG.
- JPG.
- WAV.
- MP3.
- ELF.
- Other approved binary formats.

File uploads must have size restrictions, malware scanning and safe storage.

Do not execute uploaded files directly on the application server.

## 11.4 Challenge Flag

Initially, static flags can be supported.

Example:

TG{base64_is_fun}

Future support:
- Multiple accepted flags.
- Dynamic flags.
- Per-user flags.
- Per-team flags.
- Flag expiration.

Expected flags must never be exposed through public API responses.

## 11.5 Hint System

Each challenge can have multiple hints.

Example:

Hint 1: Observe the character pattern.

Hint 2: Think about common text encoding methods.

Hint 3: Try Base64 decoding.

Hint usage may reduce the maximum score.

## 11.6 Solution Management

Each challenge should have a private solution walkthrough.

It may include:
- Explanation.
- Tools.
- Commands.
- Screenshots.
- Step-by-step investigation.
- Final flag.

Solutions should only become visible according to the challenge's unlock policy.

---

# 12. CHALLENGE CREATOR AND REVIEW WORKFLOW

Community users should be able to contribute challenges.

Workflow:

1. Creator logs in.
2. Opens the Creator Dashboard.
3. Selects Create Challenge.
4. Enters challenge information.
5. Uploads files.
6. Adds expected flag.
7. Adds hints.
8. Adds solution.
9. Submits for review.
10. Reviewer tests the challenge.
11. Reviewer approves or rejects it.
12. Approved challenge is published.

Rejected challenges should include feedback explaining what needs correction.

All publishing actions must be recorded in audit logs.

---

# 13. USER DASHBOARD

The user dashboard should display:

## Account Information
- Username.
- Profile picture.
- Account information.
- Join date.

## Learning Statistics
- Challenges completed.
- Total points.
- Learning paths completed.
- Current difficulty level.
- Recent activity.

## Achievements

Examples:
- First Blood: First challenge solved.
- Curious Mind: Five challenges completed.
- Network Explorer: Five networking challenges solved.
- Forensic Investigator: Five forensics challenges solved.
- Cryptography Learner: Ten cryptography challenges solved.

Achievements should be awarded automatically according to server-side rules.

---

# 14. SCORING AND PROGRESS SYSTEM

Each challenge will have an assigned point value.

Example:

| Difficulty | Suggested points |
|---|---:|
| Beginner | 50 |
| Easy | 100 |
| Medium | 200 |
| Hard | 350 |
| Expert | 500 |

These values are initial suggestions and may change after playtesting.

## 14.1 Flag Submission

The user submits a flag.

Backend process:

1. Authenticate user.
2. Check challenge availability.
3. Validate submission format.
4. Apply rate limits.
5. Compare against accepted flag.
6. Check whether already solved.
7. Record successful solve.
8. Award points.
9. Update progress.

## 14.2 Anti-Abuse Rules

- Rate-limit incorrect submissions.
- Prevent duplicate score awards.
- Record suspicious activity.
- Use server-side scoring.
- Prevent users from changing their own score.
- Keep solve records auditable.

---

# 15. TECHNICAL ARCHITECTURE

Recommended initial architecture:

Frontend:
Next.js and TypeScript.

Backend:
Python and FastAPI.

Database:
PostgreSQL.

Cache:
Redis.

Background jobs:
Celery.

Challenge engine:
CTFd is the authoritative challenge, submission, solve, scoring, and global event engine. It runs as a separate version-pinned service with a separate PostgreSQL database and Redis instance.

Storage:
S3-compatible object storage.

Reverse proxy:
Nginx.

Deployment:
Docker Compose for the initial environment.

Monitoring:
Prometheus and Grafana.

The application should use modular architecture so that new services can be introduced without rebuilding the entire platform.

## 15.1 High-Level Architecture

User Browser
    |
    v
Next.js Frontend
    |
    v
FastAPI Backend
    |
    +---- PostgreSQL
    |
    +---- Redis
    |
    +---- Object Storage
    |
    +---- Background Workers
    |
    +---- Challenge Runtime Service

The challenge runtime must be separated from the main application infrastructure.

---

# 16. DATABASE DESIGN

Main database entities:

## User Management
- users
- user_profiles
- roles
- permissions
- role_permissions

## Learning
- courses
- lessons
- learning_paths
- lesson_progress

## CTF
- challenges
- challenge_categories
- challenge_files
- challenge_flags
- challenge_hints
- challenge_solutions
- submissions
- solves
- user_scores

## Creator System
- creator_profiles
- challenge_reviews
- review_comments
- challenge_versions

## Platform
- notifications
- achievements
- user_achievements
- audit_logs

## Important Relationships

One user can solve many challenges.

One challenge can have multiple files.

One challenge can have multiple hints.

One challenge can have multiple accepted flags.

One challenge can have multiple submissions.

A user should normally receive points only once for solving the same challenge.

Use transactions to ensure score updates and solve records remain consistent.

---

# 17. API DESIGN

Base URL:

/api/v1/

## Authentication

POST /auth/register

POST /auth/login

POST /auth/logout

POST /auth/refresh

GET /auth/me

POST /auth/forgot-password

POST /auth/reset-password

## Challenges

GET /challenges

GET /challenges/{challenge_id}

POST /challenges

PATCH /challenges/{challenge_id}

DELETE /challenges/{challenge_id}

POST /challenges/{challenge_id}/submit

POST /challenges/{challenge_id}/hints/{hint_id}/unlock

GET /challenges/{challenge_id}/files

## Creator

GET /creator/challenges

POST /creator/challenges

POST /creator/challenges/{challenge_id}/submit-review

GET /creator/reviews

## Reviewer

GET /admin/reviews

POST /admin/reviews/{review_id}/approve

POST /admin/reviews/{review_id}/reject

## User

GET /users/me/progress

GET /users/me/achievements

GET /users/me/solves

## Administration

GET /admin/dashboard

GET /admin/users

GET /admin/challenges

GET /admin/audit-logs

All endpoints must include authentication and authorization requirements.

---

# 18. SECURITY REQUIREMENTS

Security is a core product requirement.

## Authentication
- Secure password hashing.
- Email verification.
- Password reset protection.
- Session management.
- Secure cookies where applicable.
- Multi-factor authentication as a future feature.

## Application Security
- Input validation.
- Output encoding.
- CSRF protection where applicable.
- SQL injection prevention.
- XSS prevention.
- Secure file uploads.
- Rate limiting.
- Access control.
- Secure secret management.

## Challenge Isolation

Some challenges may contain vulnerable applications or executable files.

Never run these inside the main web application process or on the production database host.

Challenge execution environments should use:
- Network isolation.
- Resource limits.
- Non-root execution.
- Restricted system permissions.
- No privileged containers.
- No host Docker socket exposure.
- No unrestricted internet access.
- Automatic cleanup.
- Monitoring and emergency shutdown.

For higher-risk workloads, use stronger isolation such as dedicated virtual machines or microVMs.

## Data Protection

- HTTPS.
- Database access restrictions.
- Encrypted backups.
- Secure storage.
- Audit logs.
- Minimal collection of personal information.
- Documented data retention policies.

---

# 19. UI/UX DESIGN GUIDELINES

## Theme

Primary: Green.

Background: White and off-white.

Text: Charcoal.

Cards: White.

Borders: Light grey.

Buttons: Green.

## Design Principles

- Responsive design.
- Mobile-first usability.
- Clear typography.
- Accessible color contrast.
- Simple navigation.
- Fast page loading.
- Consistent components.
- Minimal visual clutter.

## Main Screens

1. Landing page.
2. Login and registration.
3. User dashboard.
4. Learning paths.
5. Challenge library.
6. Challenge details.
7. Flag submission.
8. Challenge creator dashboard.
9. Challenge creation form.
10. Review dashboard.
11. Admin dashboard.
12. User profile.

---

# 20. DEVELOPMENT TECHNOLOGY STACK

Recommended stack:

| Component | Technology |
|---|---|
| Frontend | Next.js |
| Language | TypeScript |
| Styling | Tailwind CSS |
| Backend | FastAPI |
| Backend language | Python |
| Database | PostgreSQL |
| Cache | Redis |
| Job queue | Celery |
| Storage | S3-compatible |
| Reverse proxy | Nginx |
| Containers | Docker |
| Monitoring | Prometheus + Grafana |
| Version control | Git and GitHub |
| CI/CD | GitHub Actions |

These are recommended technologies, not irreversible decisions.

---

# 21. DEVELOPMENT ROADMAP

## Phase 0 — Foundation

- Finalize project identity.
- Establish project documentation.
- Create GitHub organization or repository.
- Finalize architecture.
- Define database design.
- Prepare UI wireframes.

## Phase 1 — Website Foundation

- Set up Next.js.
- Build homepage.
- Build navigation.
- Build login and registration screens.
- Build responsive design.
- Connect frontend to backend.

## Phase 2 — Authentication and Users

- Implement registration.
- Implement login.
- Implement logout.
- Implement password reset.
- Create user profiles.
- Implement RBAC.

## Phase 3 — CTF Engine

- Integrate CTFd as the challenge and scoring authority.
- Expose a safe TechGaule identity handoff to the CTFd browser UI.
- Build challenge discovery and content links in the TechGaule frontend.
- Add challenge statistics to the TechGaule dashboard.

## Phase 4 — Learning Features

- Add learning paths.
- Add lessons.
- Track progress.
- Add achievements.
- Add solution walkthroughs.

## Phase 5 — Challenge Management

- Build challenge creation.
- Add file uploads.
- Add hints and flags.
- Build reviewer dashboard.
- Implement challenge approval.
- Add publishing workflow.

## Phase 6 — Security and Testing

- Perform security testing.
- Test authentication.
- Test file uploads.
- Test challenge isolation.
- Test authorization.
- Test scoring integrity.
- Test backups and recovery.

## Phase 7 — Initial Launch

- Deploy production infrastructure.
- Configure domain and HTTPS.
- Publish initial challenges.
- Invite beta users.
- Collect feedback.
- Improve the platform.

## Future Phase — Competition Hosting

- Organized CTF events.
- Organization workspaces.
- Team competitions.
- Subscription billing.
- One-time event hosting.
- Competition reports.

---

# 22. TESTING AND QUALITY ASSURANCE

Testing should include:

## Functional Testing
- User registration.
- Login.
- Challenge browsing.
- File downloads.
- Flag submission.
- Hint unlocking.
- Score calculation.
- Challenge publishing.

## Security Testing
- Broken access control.
- SQL injection.
- XSS.
- CSRF.
- File upload vulnerabilities.
- Authentication weaknesses.
- Rate-limit bypass.
- Information disclosure.

## Performance Testing
- Concurrent users.
- Challenge listing.
- Flag submission.
- Database load.
- File download performance.

## Recovery Testing
- Database backups.
- Restore procedures.
- Application recovery.
- Storage recovery.

---

# 23. DEPLOYMENT AND INFRASTRUCTURE

## Google sign-in setup

Google sign-in uses the Google Identity Services button and verifies each ID token on the API server. To enable it:

1. Create a Web application OAuth client in Google Cloud Console.
2. Add the site's exact origins to Authorized JavaScript origins, including `https://techgauch.tech` and `https://techgaule.onrender.com` (and `http://localhost:3000` for local development).
3. Set the OAuth client ID as `GOOGLE_CLIENT_ID` on the `techgaule-api` service in Render. The value is public client configuration; do not put a client secret in the frontend.
4. Deploy the API and frontend. The Google button appears when the API reports that the client ID is configured.

The first Google sign-in creates an account only after the user accepts the Terms of Service and Privacy Policy. Existing verified TechGaule accounts can connect Google sign-in using the same verified email. If this setting is absent, email and password sign-in remain available.

Initial environments:

Development:
Local developer environment.

Testing:
Dedicated staging server.

Production:
Hardened production infrastructure.

Recommended deployment components:

- Linux server.
- Docker.
- Nginx.
- PostgreSQL.
- Redis.
- Object storage.
- HTTPS certificates.
- Firewall.
- Monitoring.
- Backup automation.

Production challenge workloads should be hosted separately from sensitive platform services.

---

# 24. BUSINESS MODEL AND FUTURE REVENUE

The initial platform should prioritize building a reliable learning community.

Potential future revenue sources:

1. Organization subscriptions.
2. One-time CTF event hosting.
3. Custom cybersecurity training.
4. Sponsored challenges.
5. Corporate training.
6. Educational partnerships.
7. Custom challenge development.

Pricing will be finalized only after market research and customer validation.

## Future Subscription Concepts

- Free.
- Starter.
- Campus.
- Professional.
- Enterprise.

These plans are intended for future organization and hosting features, not required for the initial launch.

---

# 25. FUTURE COMPETITION HOSTING

This module will be developed after the learning and practice platform becomes stable.

Future functionality:

- Create competitions.
- Configure event duration.
- Invite participants.
- Team registration.
- Assign challenges.
- Live scoreboard.
- Event reports.
- Certificates.
- Organization branding.
- Payment processing.

Both TechGaule-hosted and customer-hosted competition models are part of the long-term product vision.

---

# 26. RISKS AND MITIGATION

## Technical Risk

Risk: Challenge infrastructure may be compromised.

Mitigation: Strong workload isolation and monitoring.

## Content Risk

Risk: Incorrect or unsolvable challenges.

Mitigation: Mandatory testing and review.

## Security Risk

Risk: Flag disclosure or unauthorized access.

Mitigation: Server-side validation and strict access control.

## Financial Risk

Risk: Infrastructure expenses increase.

Mitigation: Begin with a small deployment and monitor resource usage.

## Adoption Risk

Risk: Limited initial users.

Mitigation: Community engagement, educational partnerships and useful beginner content.

---

# 27. SUCCESS METRICS

Initial success indicators:

- Registered users.
- Monthly active learners.
- Challenge completion rate.
- Number of published challenges.
- Number of challenge contributors.
- Learning path completion.
- Returning users.
- Platform availability.
- Challenge submission success rate.
- User feedback.

The initial platform should prioritize learning quality and reliability over raw registration numbers.

---

# 28. PROJECT DELIVERABLES

Expected deliverables:

1. Official TechGaule website.
2. User authentication system.
3. User dashboard.
4. Learning module.
5. CTF practice module.
6. Challenge library.
7. Challenge management dashboard.
8. Challenge creator workflow.
9. Review and approval system.
10. Scoring and progress system.
11. Database schema.
12. Backend API.
13. Deployment configuration.
14. Security documentation.
15. User documentation.
16. Developer documentation.

---

# 29. FUTURE EXPANSION

After the initial platform becomes stable, TechGaule may expand into:

- Organized national CTF competitions.
- International CTF competitions.
- Cybersecurity research.
- Malware analysis labs.
- Digital forensics labs.
- Blue-team training.
- SOC investigation scenarios.
- Enterprise security education.
- Custom security tools.
- Cybersecurity community events.

Expansion should be based on actual demand, available resources and security readiness.

---

# 30. INITIAL MVP ACCEPTANCE CRITERIA

The first public release will be considered ready when:

1. Users can register and log in.
2. Users can browse CTF challenges.
3. Users can filter by category and difficulty.
4. Users can download challenge files safely.
5. Users can submit flags.
6. Correct flags are accepted.
7. Incorrect flags are rejected.
8. Scores are awarded correctly.
9. Duplicate solves do not award duplicate points.
10. Users can view their progress.
11. Administrators can create challenges.
12. Administrators can upload challenge files.
13. Administrators can add hints and solutions.
14. Challenge creators can submit challenges.
15. Reviewers can approve or reject submissions.
16. Published challenges are visible to eligible users.
17. Unauthorized users cannot access private flags or solutions.
18. Security tests are completed.
19. Backups and restoration are tested.
20. Production deployment is documented.

---

# FINAL PROJECT DIRECTION

TechGaule will begin as a cybersecurity learning and CTF practice platform.

Its first priority is to provide a reliable environment where learners can start from basic cybersecurity knowledge and progress toward advanced practical skills.

The platform will grow through community contributions, practical challenges, research and educational partnerships.

Organized CTF competitions, paid event hosting and international expansion will be introduced after the initial platform is stable.

**TECHGAULE**

**Gaule ko Soch, Hacker ko Approach.**

Learn. Practice. Research. Grow.

*Built with curiosity. Driven by knowledge. Focused on a safer digital future.*

---

## Developer quickstart — Milestone 5

The repository includes a Next.js frontend, FastAPI API, TechGaule PostgreSQL database, and a separate CTFd/PostgreSQL deployment. For local services:

1. Copy `.env.example` to `.env`.
2. Set `SECRET_KEY` to a new value from `python -c "import secrets; print(secrets.token_hex(32))"`.
3. Generate distinct values for `CTFD_SECRET_KEY` and `CTFD_INTEGRATION_SECRET`.
4. Replace both PostgreSQL passwords and their matching database URLs. Use URL-safe characters in database passwords.
5. Configure SMTP variables to enable registration and email verification.
6. Start services with `docker compose up --build`.

The frontend is served at `http://localhost:3000`, the API at `http://localhost:8000`, and CTFd at `http://localhost:8001`. Both PostgreSQL databases and both Redis services are private to the Compose network. CTFd's first-run admin setup is managed separately from TechGaule. The TechGaule `/ctf` page creates a short-lived single-use identity handoff; `/challenges` is the CTFd-backed catalogue and challenge workspace.

Run backend tests with `cd backend && PYTHONPATH=. pytest -q`. To run the API integration tests against PostgreSQL, set `TEST_DATABASE_URL` to a **dedicated disposable test database**; the suite creates and drops a uniquely named `tg_test_*` schema. Never point it at development or production data. Run frontend checks with `pnpm lint`, `pnpm exec tsc --noEmit`, and `pnpm build`.

See [docs/architecture.md](docs/architecture.md) for the API, authentication, authorization, database, and CTFd service boundaries, and [docs/roadmap.md](docs/roadmap.md) for delivery status and remaining work. This is not a production-launch sign-off: SMTP, HTTPS/reverse proxy, secrets management, independent PostgreSQL/CTFd compatibility checks, backups, and legal/privacy review remain required.

## Milestone 3 workspace

Milestone 3 adds database-backed learning paths, enrollments, module progress, user activity, notifications, session visibility, and secure avatar uploads. Per-challenge points and solve state are displayed in the M5B challenge workspace; aggregate CTFd statistics are not yet integrated into the dashboard.

Learning paths are seeded by Alembic; enrollment and progress are user-owned and cannot be modified through another user's session. Avatar uploads must be PNG or JPEG, are content-validated with Pillow, and are stored in `AVATAR_STORAGE_DIR` outside the application source tree.

## Milestone 4 — Organizations and teams

The application includes organization creation and ownership, public/private discovery, scoped membership roles, join requests, invitation acceptance/revocation, team management, captaincy transfer, and organization/team activity records. Access decisions are enforced by FastAPI; the frontend only presents the available workflows. Organization and team invitation tokens are stored as digests, expire after seven days, and require a verified account with the invited email address. In development without SMTP, the API returns a local-only token for testing.

Start the app using the same Compose quickstart above. Organization pages are available at `/organizations`, with organization management at `/organizations/{id}` and team workspaces at `/teams/{id}`. The Alembic head migration adds lifecycle state and invitation/request tables while preserving existing organization and team data. Users may join multiple teams in an organization; removal from an organization also removes their active team memberships. CTFd remains a separate service and database.

Milestone 4 UI and SQLite migration/API tests are present. PostgreSQL-specific migration and full multi-service deployment checks remain part of the production readiness work; see [docs/roadmap.md](docs/roadmap.md).

## Practice Labs — content-only learning modules

Practice Labs are implemented as a content-only FastAPI/Next.js module. They do not execute containers or provide remote lab environments. The frontend routes are `/practice`, `/practice/[slug]`, `/practice/[slug]/work`, `/practice/my-progress`, and `/admin/practice`.

A `Lab` owns a stable slug and author; each `LabVersion` is an immutable published snapshot containing Markdown content, difficulty, estimates, category, prerequisites, and ordered checkpoints. Version status is `draft`, `published`, or `retired`. Only one published and one draft version may exist for a lab at a time. Publishing retires the previous published version, while existing attempts and completions retain their original version references.

Learners start private attempts pinned to the currently published version. Completion is created only after every mandatory checkpoint passes; optional checkpoints do not block completion. Incorrect and optional submissions do not alter historical completion records. Learner attempt and submission data is private to the owning user.

Platform permissions are separate:

- `labs.author` allows an assigned author to create and edit owned drafts.
- `labs.publish` allows a publisher to publish or retire authorized lab versions.
- `platform.admin` remains for platform-wide administration and category/author administration.

Publishers are not automatically authors, authors are not automatically publishers, and all authorization decisions are enforced by FastAPI. The `/admin/practice` capability response only controls frontend display.

## Milestone 5 — Shared CTFd identity bridge

CTFd 3.8.9 is the authoritative challenge engine and runs in team mode. TechGaule provisions CTFd identities through a 60-second, single-use token submitted in a POST body; the backend stores only a digest, and email collisions are rejected rather than auto-linked. The entry page at `/ctf` supports individual practice or an active TechGaule team. A TechGaule team captain must complete the first CTFd login; captain changes synchronize on the next authenticated request. Team selection is stable after the first CTFd login to protect team-scoped solves and scores; a removed or archived membership immediately loses access and requires administrator reconciliation before changing teams.

The deployment scope is one shared practice CTFd instance and one global event. Organization-private competitions and multiple independently isolated events are deferred. CTFd uses a separate PostgreSQL database, Redis service, and upload volume. Upstream CTFd recommends MySQL; this deployment adds a PostgreSQL driver to the pinned image, so PostgreSQL compatibility and full Docker startup are still unverified and must be tested before production.

### Milestone 5A verification — 2026-12-01

The local configuration retains PostgreSQL 17 for CTFd only as a temporary compatibility choice: upstream recommends MySQL and cautions that PostgreSQL use is uncommon and may be deprecated. Existing CTFd database and upload volumes were found, but the local `.env` and credentials were unavailable. No switch or modification to those volumes was attempted.

The 39 backend tests passed on both SQLite and a disposable PostgreSQL 17 database; the CTFd custom image built, and a disposable CTFd/PostgreSQL/Redis setup completed migrations and served after restart. API-backed SSO, linked identity reuse, replay rejection, CTFd email-collision rejection, and team-captain provisioning passed. Frontend lint, TypeScript, and production build passed. The API/worker image build remains blocked: host package download and verified TLS work, but TLS handshakes time out from Python containers on both bridge and host networks. The full Compose stack and actual browser-based SSO remain unverified. All six existing Compose volumes were preserved. Do not treat Milestone 5 as production-ready; see [docs/architecture.md](docs/architecture.md) and [docs/roadmap.md](docs/roadmap.md) for evidence and remaining work.

### Milestone 5B — CTFd challenge workspace (development-only)

The `/challenges` workspace reads challenge metadata from the authenticated CTFd API and sends flag attempts and hint unlocks back through CTFd. CTFd remains authoritative for visibility, accepted flags, hint costs, team solves, and scoring; FastAPI also enforces a five-attempt-per-user/per-challenge rolling one-minute limit and accepts only `TechGaule{...}` flag syntax. Personal dashboard points and rank come from CTFd's team score, including hint deductions. Hints are unlocked in order, and challenge walkthroughs remain in authoring storage until CTFd confirms the mapped team solved the published challenge. The browser never receives the integration secret or CTFd's signed attachment token; attachment downloads are authenticated through FastAPI. Challenge descriptions and walkthroughs are rendered as sanitized Markdown, not trusted HTML. CTFd 3.8.9 does not provide a standard difficulty field: the workspace shows difficulty only when a custom field exists or a challenge has a `difficulty:` tag with one of `beginner`, `easy`, `medium`, `hard`, or `expert`; otherwise it remains unrated.

This feature is development-only until its focused tests pass and it has been checked against a live CTFd deployment. Browser SSO, live hint/attachment flows, full Compose startup, PostgreSQL compatibility, and production HTTPS remain unverified. M5A stays blocked by container TLS egress and deployment verification; do not treat either milestone as production-ready.
