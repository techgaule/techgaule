import type { Metadata } from "next";
import Footer from "@/components/layout/Footer";
import Navbar from "@/components/layout/Navbar";

export const metadata: Metadata = {
  title: "Terms of Service — TechGaule",
  description: "Draft terms for using TechGaule's cybersecurity learning platform.",
};

export default function TermsPage() {
  return (
    <>
      <Navbar />
      <main className="legal-page">
        <article className="legal-container legal-document">
          <p className="eyebrow">TechGaule · Draft</p>
          <h1>Terms of Service</h1>
          <p className="legal-draft-notice">
            DRAFT — This document needs legal review and completion before public launch. It is not
            a final agreement or legal advice.
          </p>

          <p>
            These draft terms describe expected use of TechGaule, a cybersecurity learning and
            individual practice platform. By using an account, you agree to follow these terms and
            the laws that apply to you.
          </p>

          <h2>Accounts and security</h2>
          <p>
            Give accurate account information, keep your sign-in details private, and tell the
            platform operator through the published contact channel if you suspect someone has
            accessed your account. You are responsible for activity performed through your account
            until it is secured or disabled.
          </p>

          <h2>Authorized learning and lab use</h2>
          <p>
            Use cybersecurity exercises only on systems and challenge environments that TechGaule
            explicitly provides for practice, or on other systems for which you have clear,
            current authorization. A lesson or challenge is not permission to test a real system.
            Follow each lab&apos;s scope and rules, and stop if you are unsure whether an action is
            authorized.
          </p>

          <h2>Prohibited use</h2>
          <ul>
            <li>Accessing, scanning, disrupting, or changing systems without authorization.</li>
            <li>Using the service to steal credentials, deploy malware, or harm other people.</li>
            <li>Interfering with the platform, evading its safeguards, or abusing other accounts.</li>
            <li>Submitting content that you do not have the right to share or that violates the law.</li>
          </ul>

          <h2>User-submitted content</h2>
          <p>
            You remain responsible for content you submit, including challenge material and
            attachments. Do not include private data, secrets, or material you are not authorized
            to share. To operate, display, and protect the service, TechGaule may store and process
            submitted content. Content may be reviewed or removed when needed to address safety,
            rights, or service-integrity concerns. The exact content licence and moderation process
            must be finalized before launch.
          </p>

          <h2>Service changes and availability</h2>
          <p>
            Features and learning material may change as the platform develops. The service may be
            unavailable during maintenance or because of operational problems. This educational
            service is not a substitute for professional security advice or authorization.
          </p>

          <h2>Suspension and account termination</h2>
          <p>
            TechGaule may restrict, suspend, or terminate an account when needed to protect people,
            systems, or the service, or to respond to suspected misuse. A user who believes an
            action was mistaken may contact the operator through the contact method published on
            the official TechGaule site. The detailed notice, appeal, and account-closure process
            remains to be defined.
          </p>

          <h2>Contact and legal review</h2>
          <p>
            For account, safety, or terms questions, use the contact channel published on the
            official TechGaule website. No legal entity, postal address, governing law, or response
            deadline is specified in this draft; those details require review before launch.
          </p>
        </article>
      </main>
      <Footer />
    </>
  );
}
