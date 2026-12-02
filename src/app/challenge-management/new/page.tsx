"use client";

import Link from "next/link";
import { DraftEditor } from "../ChallengeStudio";

export default function NewChallengePage() {
  return (
    <main className="challenge-studio">
      <div className="challenge-studio-shell">
        <header className="studio-header">
          <div>
            <Link href="/challenge-management" className="studio-back">← Challenge studio</Link>
            <p className="studio-eyebrow">Challenge authoring</p>
            <h1>Create a challenge</h1>
            <p>Prepare a safe, skill-focused challenge for independent review.</p>
          </div>
        </header>
        <DraftEditor />
      </div>
    </main>
  );
}
