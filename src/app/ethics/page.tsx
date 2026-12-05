import type { Metadata } from "next";
import Footer from "@/components/layout/Footer";
import Navbar from "@/components/layout/Navbar";

export const metadata: Metadata = {
  title: "Rules of Engagement & Ethics — TechGaule",
  description: "Rules for authorized cybersecurity learning and responsible disclosure at TechGaule.",
};

export default function EthicsPage() {
  return (
    <>
      <Navbar />
      <main className="legal-page">
        <article className="legal-container legal-document">
          <p className="eyebrow">TechGaule · Draft</p>
          <h1>Rules of Engagement &amp; Ethics</h1>
          <p className="legal-draft-notice">
            DRAFT — This policy needs operator and legal review before public launch. The operator
            must publish a monitored security contact channel before accepting vulnerability reports.
          </p>

          <p>
            TechGaule provides cybersecurity education. Curiosity and learning do not grant
            permission to test a system. Use only the practice targets and accounts explicitly
            provided for an exercise, or systems for which you have separate, current authorization.
          </p>

          <h2>Authorized scope</h2>
          <ul>
            <li>Stay within the target, accounts, data, and techniques explicitly named by a lab or challenge.</li>
            <li>Use challenge files and environments only for the learning activity for which they were provided.</li>
            <li>Stop and ask for clarification if the scope or authorization is unclear.</li>
            <li>Do not test another learner&apos;s account, device, or work without their explicit permission.</li>
          </ul>

          <h2>TechGaule infrastructure is out of scope</h2>
          <p>
            Unless TechGaule has provided explicit written authorization for a specific test,
            do not scan, probe, fuzz, exploit, stress, or attempt to access TechGaule&apos;s website,
            API, CTFd instance, storage, network, staff accounts, or other platform infrastructure.
            Do not bypass platform controls, enumerate private data, or use challenge uploads as a
            way to execute code against the service.
          </p>

          <h2>Prohibited activity</h2>
          <ul>
            <li>Denial-of-service, traffic flooding, destructive testing, or disrupting a service or user.</li>
            <li>Credential theft, phishing, impersonation, malware, persistence, or unauthorized access.</li>
            <li>Accessing, copying, changing, or publishing data outside the authorized exercise.</li>
            <li>Using a lab technique against real people or systems without permission.</li>
            <li>Publishing flags, private challenge material, or another person&apos;s data without authorization.</li>
          </ul>

          <h2>If you discover a vulnerability</h2>
          <ol>
            <li>Stop testing as soon as you have enough evidence to describe the issue safely.</li>
            <li>Do not access additional data, change or delete data, establish persistence, or share exploit details publicly.</li>
            <li>Record the affected TechGaule service, time, minimal reproduction steps, and impact; remove secrets and personal data from evidence.</li>
            <li>Report it through the official security contact channel published by TechGaule and allow the operator to investigate and coordinate a fix.</li>
          </ol>
          <p>
            Do not include live credentials, challenge flags, or unnecessary personal data in a
            report. No response deadline or coordinated-disclosure commitment is established by
            this draft. The operator must publish a monitored reporting channel and handling
            expectations before public launch.
          </p>

          <h2>Challenge and community content</h2>
          <p>
            Submit only challenge content and files you have the right to share. Do not include
            real credentials, personal information, malware intended to harm, or instructions to
            attack systems outside the challenge scope. Follow the platform&apos;s Terms of Service
            and any additional rules shown in a lab.
          </p>
        </article>
      </main>
      <Footer />
    </>
  );
}
