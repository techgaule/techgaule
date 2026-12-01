"use client";

import { FormEvent, useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { apiRequest } from "@/lib/api";

type Organization = {
  id: string;
  name: string;
  slug: string;
  role: string;
  description: string;
  visibility: "public" | "private";
};

export default function OrganizationsPage() {
  const router = useRouter();
  const [organizations, setOrganizations] = useState<Organization[]>([]);
  const [name, setName] = useState("");
  const [slug, setSlug] = useState("");
  const [visibility, setVisibility] = useState<"public" | "private">("private");
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    apiRequest<{ items: Organization[] }>("/organizations")
      .then((result) => setOrganizations(result.items))
      .catch(() => router.replace("/login?next=/organizations"));
  }, [router]);

  async function createOrganization(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const created = await apiRequest<Organization>("/organizations", {
        method: "POST",
        body: JSON.stringify({ name, slug, visibility }),
      });
      setOrganizations((current) => [...current.filter((item) => item.id !== created.id), created]);
      setName("");
      setSlug("");
      router.push(`/organizations/${created.id}`);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not create organization.");
    } finally {
      setBusy(false);
    }
  }

  async function requestMembership(organizationId: string) {
    setBusy(true);
    setError("");
    setNotice("");
    try {
      await apiRequest(`/organizations/${organizationId}/join-requests`, { method: "POST" });
      setNotice("Your request was sent to the organization administrators.");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not request membership.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="account-page">
      <div className="account-container">
        <Link href="/dashboard" className="account-back-link">← Dashboard</Link>
        <header className="account-header">
          <div>
            <p className="eyebrow">Community spaces</p>
            <h1>Organizations</h1>
            <p className="account-muted">Create a community or discover public organizations.</p>
          </div>
        </header>
        {error ? <p className="auth-alert auth-alert-error" role="alert">{error}</p> : null}
        {notice ? <p className="auth-alert auth-alert-success" role="status">{notice}</p> : null}

        <section className="account-panel">
          <div className="account-panel-heading">
            <div><h2>Create an organization</h2><p>You will become its owner.</p></div>
          </div>
          <form className="account-form" onSubmit={(event) => void createOrganization(event)}>
            <label className="auth-field">
              Name
              <input required minLength={2} maxLength={120} value={name} onChange={(event) => setName(event.target.value)} />
            </label>
            <label className="auth-field">
              URL slug
              <input required minLength={3} maxLength={80} pattern="[a-z0-9]+(?:-[a-z0-9]+)*" value={slug} onChange={(event) => setSlug(event.target.value)} />
            </label>
            <label className="auth-field">
              Visibility
              <select value={visibility} onChange={(event) => setVisibility(event.target.value as "public" | "private")}>
                <option value="private">Private</option>
                <option value="public">Public</option>
              </select>
            </label>
            <button className="button button-primary" type="submit" disabled={busy}>Create organization</button>
          </form>
        </section>

        <section className="account-panel">
          <div className="account-panel-heading">
            <div><h2>Your organizations and public communities</h2><p>Membership and team permissions are enforced by the API.</p></div>
          </div>
          <div className="dashboard-path-grid">
            {organizations.map((organization) => (
              <article className="dashboard-path-card" key={organization.id}>
                <span className="eyebrow">{organization.role === "public" ? "Public community" : organization.role}</span>
                <h3>{organization.name}</h3>
                <p>{organization.description || "A TechGaule learning community."}</p>
                {organization.role === "public" ? (
                  <button className="button button-secondary" type="button" disabled={busy} onClick={() => void requestMembership(organization.id)}>
                    Request to join
                  </button>
                ) : (
                  <Link className="button button-secondary" href={`/organizations/${organization.id}`}>Open organization</Link>
                )}
              </article>
            ))}
            {organizations.length === 0 ? <p>No organizations found yet.</p> : null}
          </div>
        </section>
      </div>
    </main>
  );
}
