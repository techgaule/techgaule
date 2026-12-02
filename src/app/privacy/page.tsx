import type { Metadata } from "next";
import Footer from "@/components/layout/Footer";
import Navbar from "@/components/layout/Navbar";

export const metadata: Metadata = {
  title: "Privacy Policy — TechGaule",
  description: "Draft privacy information for TechGaule accounts and learning activity.",
};

export default function PrivacyPage() {
  return (
    <>
      <Navbar />
      <main className="legal-page">
        <article className="legal-container legal-document">
          <p className="eyebrow">TechGaule · Draft</p>
          <h1>Privacy Policy</h1>
          <p className="legal-draft-notice">
            DRAFT — This document needs legal review and completion before public launch. It does
            not make a regulatory-compliance or privacy guarantee.
          </p>

          <p>
            This draft explains the information TechGaule uses to provide cybersecurity learning,
            account, and individual CTF practice features. The operator must confirm the final
            purposes, service providers, retention periods, and contact process before launch.
          </p>

          <h2>Information used</h2>
          <ul>
            <li>Account details such as username, email address, and profile information.</li>
            <li>Authentication and security data, including session records and one-time-token digests.</li>
            <li>Learning progress, challenge submissions, results, and activity needed to show your progress.</li>
            <li>Content and attachments that you choose to submit.</li>
            <li>Operational and security events used to protect accounts and investigate misuse.</li>
          </ul>

          <h2>How information is used</h2>
          <p>
            Information supports account creation and sign-in, email verification and password
            recovery, learning progress, challenge access and scoring, support, service operation,
            abuse prevention, and security auditing. Authentication cookies are used to keep you
            signed in and protect state-changing requests.
          </p>

          <h2>Security records</h2>
          <p>
            TechGaule keeps records needed to protect accounts and operate the platform. These can
            include security audit events, session status, and hashed client identifiers used by
            rate limits. Passwords and one-time email tokens are not stored as readable values.
            Security records may be reviewed when investigating a reported incident or misuse.
          </p>

          <h2>Service providers and disclosure</h2>
          <p>
            The platform relies on infrastructure and service components to host the website,
            API, database, email delivery, and CTF practice. Information may be processed by the
            providers selected for those functions, or disclosed when required to address security
            incidents or valid legal requests. The operator must publish the actual provider list,
            locations, and applicable transfer details before launch.
          </p>

          <h2>Retention and account closure</h2>
          <p>
            Information is retained to provide the service and protect its security. This draft
            does not set retention periods or promise deletion timelines; the operator must define
            those rules and a process for account closure and privacy requests before launch.
            Account access may also be suspended or terminated as described in the Terms of
            Service.
          </p>

          <h2>Your choices and contact</h2>
          <p>
            You can edit some profile information in account settings. For privacy questions,
            access or correction requests, or account-closure requests, use the contact channel
            published on the official TechGaule website. The operator must confirm the available
            request process and response expectations before public launch.
          </p>
        </article>
      </main>
      <Footer />
    </>
  );
}
