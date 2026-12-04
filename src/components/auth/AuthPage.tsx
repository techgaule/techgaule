"use client";

import { useEffect, useRef, useState } from "react";
import type { FormEvent, ReactNode } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import AuthShell from "@/components/auth/AuthShell";
import GoogleSignInButton from "@/components/auth/GoogleSignInButton";
import { apiRequest } from "@/shared/api/client";

export type AuthMode = "login" | "register" | "forgot" | "reset" | "verify";

type AuthPageProps = {
  mode: AuthMode;
};

type FormValues = {
  full_name: string;
  username: string;
  email: string;
  password: string;
  confirm_password: string;
  accept_terms: boolean;
};

const initialValues: FormValues = {
  full_name: "",
  username: "",
  email: "",
  password: "",
  confirm_password: "",
  accept_terms: false,
};

const copy: Record<
  Exclude<AuthMode, "verify">,
  { title: string; description: string; footer: ReactNode }
> = {
  login: {
    title: "Welcome back",
    description: "Sign in to continue learning with TechGaule.",
    footer: (
      <>
        New to TechGaule? <Link href="/register">Create an account</Link>
      </>
    ),
  },
  register: {
    title: "Create your account",
    description: "Join the community and start building practical security skills.",
    footer: (
      <>
        Already have an account? <Link href="/login">Sign in</Link>
      </>
    ),
  },
  forgot: {
    title: "Reset your password",
    description: "Enter the email address linked to your account.",
    footer: (
      <>
        Remembered your password? <Link href="/login">Back to sign in</Link>
      </>
    ),
  },
  reset: {
    title: "Choose a new password",
    description: "Use a strong password you have not used for TechGaule before.",
    footer: (
      <>
        Need a new reset link? <Link href="/forgot-password">Request one</Link>
      </>
    ),
  },
};

function Field({
  id,
  label,
  type = "text",
  value,
  onChange,
  autoComplete,
  required = true,
  minLength,
  maxLength,
  help,
}: {
  id: string;
  label: string;
  type?: string;
  value: string;
  onChange: (value: string) => void;
  autoComplete?: string;
  required?: boolean;
  minLength?: number;
  maxLength?: number;
  help?: string;
}) {
  return (
    <label className="auth-field" htmlFor={id}>
      <span>{label}</span>
      <input
        id={id}
        name={id}
        type={type}
        value={value}
        onChange={(event) => onChange(event.target.value)}
        autoComplete={autoComplete}
        required={required}
        minLength={minLength}
        maxLength={maxLength}
      />
      {help ? <small>{help}</small> : null}
    </label>
  );
}

function Alert({
  children,
  kind,
}: {
  children: string;
  kind: "error" | "success";
}) {
  return (
    <p className={`auth-alert auth-alert-${kind}`} role={kind === "error" ? "alert" : "status"}>
      {children}
    </p>
  );
}

export default function AuthPage({ mode }: AuthPageProps) {
  const router = useRouter();
  const [values, setValues] = useState(initialValues);
  const [login, setLogin] = useState("");
  const [needsVerificationEmail, setNeedsVerificationEmail] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const verifyStarted = useRef(false);

  useEffect(() => {
    if (mode !== "login" && mode !== "register") return;
    let active = true;
    apiRequest("/auth/me").then(() => {
      if (!active) return;
      const requested = new URLSearchParams(window.location.search).get("next");
      let destination = "/dashboard";
      if (requested?.startsWith("/") && !requested.startsWith("//") && !requested.includes("\\")) {
        const parsed = new URL(requested, window.location.origin);
        if (parsed.origin === window.location.origin) destination = `${parsed.pathname}${parsed.search}${parsed.hash}`;
      }
      router.replace(destination);
    }).catch(() => {
      // A logged-out or offline visitor should still be able to use the form.
    });
    return () => {
      active = false;
    };
  }, [mode, router]);

  useEffect(() => {
    if (mode !== "verify" || verifyStarted.current) {
      return;
    }

    const verificationToken = new URLSearchParams(window.location.hash.slice(1)).get("token");
    if (!verificationToken) {
      Promise.resolve().then(() => setNeedsVerificationEmail(true));
      return;
    }

    verifyStarted.current = true;
    window.history.replaceState(null, "", "/verify-email");
    void Promise.resolve()
      .then(() => {
        setBusy(true);
        return apiRequest<{ full_name: string }>("/auth/verify-email", {
          method: "POST",
          body: JSON.stringify({ token: verificationToken }),
        });
      })
      .then(() => {
        setMessage("Your email is verified. You can now use your TechGaule account.");
      })
      .catch((reason: unknown) => {
        setError(reason instanceof Error ? reason.message : "Email verification failed.");
      })
      .finally(() => setBusy(false));
  }, [mode]);

  function setValue(field: keyof FormValues, value: string | boolean) {
    setValues((current) => ({ ...current, [field]: value }));
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    setMessage("");
    setBusy(true);
    try {
      if (mode === "register") {
        await apiRequest("/auth/register", {
          method: "POST",
          body: JSON.stringify(values),
        });
        setMessage(
          "If registration can proceed, check your email for next steps. If you already have an account, try signing in or requesting a password reset.",
        );
      } else if (mode === "login") {
        await apiRequest("/auth/login", {
          method: "POST",
          body: JSON.stringify({ login, password: values.password }),
        });
        const requestedPath = new URLSearchParams(window.location.search).get("next");
        let destination = "/dashboard";
        if (requestedPath?.startsWith("/") && !requestedPath.startsWith("//") && !requestedPath.includes("\\")) {
          const parsed = new URL(requestedPath, window.location.origin);
          if (parsed.origin === window.location.origin) {
            destination = `${parsed.pathname}${parsed.search}${parsed.hash}`;
          }
        }
        router.push(destination);
        router.refresh();
      } else if (mode === "forgot") {
        await apiRequest("/auth/forgot-password", {
          method: "POST",
          body: JSON.stringify({ email: values.email }),
        });
        setMessage("If an account matches that email, password reset instructions will be sent.");
      } else if (mode === "reset") {
        const resetToken = new URLSearchParams(window.location.hash.slice(1)).get("token");
        if (!resetToken) {
          setError("This reset link is missing its token. Request another link.");
          return;
        }
        await apiRequest("/auth/reset-password", {
          method: "POST",
          body: JSON.stringify({ token: resetToken, new_password: values.password }),
        });
        setMessage("Password updated. You can now sign in with your new password.");
      } else if (mode === "verify") {
        await apiRequest("/auth/resend-verification", {
          method: "POST",
          body: JSON.stringify({ email: values.email }),
        });
        setMessage("If verification is needed, an email will be sent.");
      }
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Something went wrong. Please try again.");
    } finally {
      setBusy(false);
    }
  }

  if (mode === "verify") {
    return (
      <AuthShell
        title="Verify your email"
        description="We are checking your secure verification link."
        footer={
          <>
            <Link href="/login">Continue to sign in</Link>
          </>
        }
      >
        {busy ? <p className="auth-loading" role="status">Verifying your email…</p> : null}
        {message ? <Alert kind="success">{message}</Alert> : null}
        {error ? <Alert kind="error">{error}</Alert> : null}
        {needsVerificationEmail ? (
          <form className="auth-form" onSubmit={submit}>
            <p className="auth-helper">
              The link may be missing or expired. Enter your email to request a new one.
            </p>
            <Field
              id="email"
              label="Email address"
              type="email"
              value={values.email}
              onChange={(value) => setValue("email", value)}
              autoComplete="email"
            />
            {error ? <Alert kind="error">{error}</Alert> : null}
            {message ? <Alert kind="success">{message}</Alert> : null}
            <button className="button button-primary auth-submit" type="submit" disabled={busy}>
              {busy ? "Please wait…" : "Resend verification email"}
            </button>
          </form>
        ) : null}
        {!busy && message && !needsVerificationEmail ? (
          <Link className="button button-primary auth-submit" href="/dashboard">
            Continue to dashboard
          </Link>
        ) : null}
      </AuthShell>
    );
  }

  const pageCopy = copy[mode];

  return (
    <AuthShell
      title={pageCopy.title}
      description={pageCopy.description}
      footer={pageCopy.footer}
    >
      <form className="auth-form" onSubmit={submit}>
        {mode === "register" ? (
          <>
            <Field
              id="full_name"
              label="Full name"
              value={values.full_name}
              onChange={(value) => setValue("full_name", value)}
              autoComplete="name"
              minLength={2}
              maxLength={120}
            />
            <Field
              id="username"
              label="Username"
              value={values.username}
              onChange={(value) => setValue("username", value)}
              autoComplete="username"
              minLength={3}
              maxLength={32}
              help="3–32 letters, numbers, dots, dashes, or underscores."
            />
          </>
        ) : null}

        {mode === "login" ? (
          <>
            <label className="auth-checkbox" htmlFor="google-accept-terms">
              <input
                type="checkbox"
                id="google-accept-terms"
                checked={values.accept_terms}
                onChange={(event) => setValue("accept_terms", event.target.checked)}
              />
              <span>If you are new here, you agree to the Terms of Service and Privacy Policy to create an account with Google.</span>
            </label>
            <p className="auth-terms-links">
              <Link href="/terms">Terms of Service</Link>{" · "}<Link href="/privacy">Privacy Policy</Link>
            </p>
          </>
        ) : null}

        {mode === "login" ? (
          <Field
            id="login"
            label="Email or username"
            value={login}
            onChange={setLogin}
            autoComplete="username"
          />
        ) : null}

        {mode !== "login" && mode !== "reset" ? (
          <Field
            id="email"
            label="Email address"
            type="email"
            value={values.email}
            onChange={(value) => setValue("email", value)}
            autoComplete="email"
          />
        ) : null}

        {mode === "login" || mode === "register" || mode === "reset" ? (
          <Field
            id="password"
            label={mode === "login" ? "Password" : "Password"}
            type="password"
            value={values.password}
            onChange={(value) => setValue("password", value)}
            autoComplete={mode === "login" ? "current-password" : "new-password"}
            minLength={mode === "login" ? 1 : 12}
            maxLength={128}
            help={mode === "login" ? undefined : "12–128 characters with upper/lowercase, a number, and a symbol."}
          />
        ) : null}

        {mode === "register" ? (
          <>
            <Field
              id="confirm_password"
              label="Confirm password"
              type="password"
              value={values.confirm_password}
              onChange={(value) => setValue("confirm_password", value)}
              autoComplete="new-password"
              minLength={12}
              maxLength={128}
            />
            <label className="auth-checkbox" htmlFor="accept-terms">
              <input
                type="checkbox"
                id="accept-terms"
                name="accept_terms"
                checked={values.accept_terms}
                onChange={(event) => setValue("accept_terms", event.target.checked)}
                required
              />
              <span>I accept the Terms of Service and Privacy Policy.</span>
            </label>
            <p className="auth-terms-links">
              <Link href="/terms">Read the Terms of Service</Link>
              {" · "}
              <Link href="/privacy">Read the Privacy Policy</Link>
            </p>
          </>
        ) : null}

        {mode === "login" ? (
          <div className="auth-inline-link">
            <Link href="/forgot-password">Forgot password?</Link>
          </div>
        ) : null}

        {error ? <Alert kind="error">{error}</Alert> : null}
        {message ? (
          <>
            <Alert kind="success">{message}</Alert>
            {mode === "register" ? (
              <Link className="auth-helper-link" href="/verify-email">
                Resend verification email
              </Link>
            ) : null}
            {mode === "reset" ? (
              <Link className="auth-helper-link" href="/login">
                Continue to sign in
              </Link>
            ) : null}
          </>
        ) : null}

        {mode === "login" || mode === "register" ? (
          <>
            <div className="auth-divider" aria-hidden="true"><span>or</span></div>
            <GoogleSignInButton acceptTerms={values.accept_terms} requireTerms={mode === "register"} />
          </>
        ) : null}

        <button className="button button-primary auth-submit" type="submit" disabled={busy}>
          {busy
            ? "Please wait…"
            : mode === "register"
              ? "Create account"
              : mode === "login"
                ? "Sign in"
                : mode === "forgot"
                  ? "Send reset link"
                  : "Update password"}
        </button>
      </form>
    </AuthShell>
  );
}
