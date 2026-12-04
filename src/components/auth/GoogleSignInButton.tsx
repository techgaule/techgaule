"use client";

import { useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { apiRequest } from "@/shared/api/client";

type GoogleConfig = { enabled: boolean; client_id: string | null };
type GoogleNonce = { nonce: string };

declare global {
  interface Window {
    google?: {
      accounts: {
        id: {
          initialize: (options: {
            client_id: string;
            nonce: string;
            callback: (response: { credential?: string }) => void;
          }) => void;
          renderButton: (element: HTMLElement, options: Record<string, string>) => void;
        };
      };
    };
  }
}

export default function GoogleSignInButton({
  acceptTerms,
  requireTerms = false,
}: {
  acceptTerms: boolean;
  requireTerms?: boolean;
}) {
  const router = useRouter();
  const buttonContainer = useRef<HTMLDivElement>(null);
  const acceptedTerms = useRef(acceptTerms);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [enabled, setEnabled] = useState(false);

  useEffect(() => {
    acceptedTerms.current = acceptTerms;
  }, [acceptTerms]);

  useEffect(() => {
    let active = true;
    let rendered = false;
    const buttonElement = buttonContainer.current;
    const render = (clientId: string, nonce: string) => {
      if (!active || rendered || !window.google || !buttonElement) return;
      rendered = true;
      window.google.accounts.id.initialize({
        client_id: clientId,
        nonce,
        callback: async ({ credential }) => {
          if (!credential || !active) return;
          setBusy(true);
          setError("");
          try {
            await apiRequest("/auth/google", {
              method: "POST",
              body: JSON.stringify({ credential, accept_terms: acceptedTerms.current }),
            });
            const requested = new URLSearchParams(window.location.search).get("next");
            let destination = "/dashboard";
            if (requested?.startsWith("/") && !requested.startsWith("//") && !requested.includes("\\")) {
              const parsed = new URL(requested, window.location.origin);
              if (parsed.origin === window.location.origin) destination = `${parsed.pathname}${parsed.search}${parsed.hash}`;
            }
            router.replace(destination);
            router.refresh();
          } catch (reason) {
            setError(reason instanceof Error ? reason.message : "Google sign-in failed. Please try again.");
            setBusy(false);
          }
        },
      });
      window.google.accounts.id.renderButton(buttonElement, {
        type: "standard",
        theme: "outline",
        size: "large",
        text: "continue_with",
        shape: "rectangular",
        width: "360",
      });
      setEnabled(true);
    };

    void Promise.all([
      apiRequest<GoogleConfig>("/auth/google/config"),
      apiRequest<GoogleNonce>("/auth/google/nonce"),
    ]).then(([config, { nonce }]) => {
      if (!active || !config.enabled || !config.client_id) return;
      if (window.google) {
        render(config.client_id, nonce);
        return;
      }
      const script = document.querySelector<HTMLScriptElement>('script[src="https://accounts.google.com/gsi/client"]');
      if (script) {
        script.addEventListener("load", () => render(config.client_id!, nonce), { once: true });
        return;
      }
      const googleScript = document.createElement("script");
      googleScript.src = "https://accounts.google.com/gsi/client";
      googleScript.async = true;
      googleScript.defer = true;
      googleScript.onload = () => render(config.client_id!, nonce);
      googleScript.onerror = () => active && setError("Google sign-in could not load. Please use your email and password.");
      document.head.appendChild(googleScript);
    }).catch(() => {
      // Keep email and password sign-in available when Google sign-in is not configured.
    });

    return () => {
      active = false;
      buttonElement?.replaceChildren();
    };
  }, [router]);

  return (
    <div className="google-sign-in" hidden={!enabled && !error}>
      <div className="google-sign-in-button" ref={buttonContainer} hidden={!enabled || (requireTerms && !acceptTerms)} aria-label="Continue with Google" />
      {requireTerms && !acceptTerms ? <p className="auth-loading">Accept the terms above to create an account with Google.</p> : null}
      {busy ? <p className="auth-loading" role="status">Signing in with Google…</p> : null}
      {error ? <p className="auth-alert auth-alert-error" role="alert">{error}</p> : null}
    </div>
  );
}
