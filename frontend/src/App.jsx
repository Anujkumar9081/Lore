import Dashboard from "./Workspace";
import React, { useCallback, useEffect, useRef, useState } from "react";
import {
  Bot,
  Check,
  Database,
  KeyRound,
  LoaderCircle,
  ShieldCheck,
  UserRound,
} from "lucide-react";
import { request } from "./api";
import { BusyButton, Logo, Notice } from "./components";

const ACCOUNTS = [
  {
    name: "Staff",
    username: "demo.staff",
    detail: "Internal knowledge",
    icon: UserRound,
  },
  {
    name: "Manager",
    username: "demo.manager",
    detail: "Includes restricted records",
    icon: ShieldCheck,
  },
  {
    name: "External",
    username: "demo.external",
    detail: "Test access refusals",
    icon: KeyRound,
  },
  {
    name: "Admin",
    username: "demo.admin",
    detail: "Import and manage ownership",
    icon: Database,
  },
  {
    name: "Agent",
    username: "demo.agent",
    detail: "Scoped payment context",
    icon: Bot,
  },
  {
    name: "External agent",
    username: "demo.external-agent",
    detail: "Test agent refusals",
    icon: Bot,
  },
];

function storedToken() {
  try {
    return sessionStorage.getItem("lore-token") || "";
  } catch {
    return "";
  }
}

function Login({ onLogin, message }) {
  const [username, setUsername] = useState("demo.staff");
  const [password, setPassword] = useState("ContextDemo!2026");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  async function submit(event) {
    event.preventDefault();
    setError("");
    setBusy(true);
    try {
      const result = await request("/api/auth/login", {
        method: "POST",
        body: { username, password },
      });
      onLogin(result.data.access_token);
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <main className="login-page">
      <section className="login-story">
        <Logo light />
        <div className="login-intro">
          <span className="kicker">ORGANIZATIONAL MEMORY</span>
          <h1>
            There’s a story
            <br />
            behind every
            <br />
            <em>decision.</em>
          </h1>
          <p>
            Find what was decided, why it changed,
            <br className="desktop-only" /> and which evidence you can trust.
          </p>
        </div>
        <div className="story-timeline">
          <div>
            <span className="story-dot" />
            <div>
              <span className="story-label">The first decision</span>
              <strong>PostgreSQL for the pilot</strong>
            </div>
          </div>
          <div>
            <span className="story-dot active" />
            <div>
              <span className="story-label">The approved change</span>
              <strong>CockroachDB for multiple regions</strong>
            </div>
            <Check size={17} />
          </div>
          <div>
            <span className="story-dot hollow" />
            <div>
              <span className="story-label">The later suggestion</span>
              <strong>A proposal. Not an approval.</strong>
            </div>
          </div>
        </div>
        <div className="login-story-footer">
          A fictional example. Real evidence rules.<span>INNOVEDAM 2026</span>
        </div>
      </section>
      <section className="login-form-side">
        <div className="login-form-wrap">
          <div className="mobile-brand">
            <Logo />
          </div>
          <span className="eyebrow">YOUR LORE WORKSPACE</span>
          <h2>Let’s find the context.</h2>
          <p className="login-subtitle">
            Start as Staff to ask questions. Choose Admin to import data.
          </p>
          <div className="account-grid">
            {ACCOUNTS.filter((account) =>
              ["Staff", "Admin"].includes(account.name),
            ).map((account) => (
              <button
                key={account.username}
                type="button"
                disabled={busy}
                className={`account-choice ${username === account.username ? "selected" : ""}`}
                aria-pressed={username === account.username}
                onClick={() => {
                  setUsername(account.username);
                  setPassword("ContextDemo!2026");
                  setError("");
                }}
              >
                <account.icon size={18} />
                <span>
                  <strong>{account.name}</strong>
                  <small>{account.detail}</small>
                </span>
                {username === account.username && <Check size={14} />}
              </button>
            ))}
          </div>
          <details className="other-roles">
            <summary>Test another access role</summary>{" "}
            <div className="account-grid">
              {ACCOUNTS.filter(
                (account) => !["Staff", "Admin"].includes(account.name),
              ).map((account) => (
                <button
                  key={account.username}
                  type="button"
                  disabled={busy}
                  className={`account-choice ${username === account.username ? "selected" : ""}`}
                  aria-pressed={username === account.username}
                  onClick={() => {
                    setUsername(account.username);
                    setPassword("ContextDemo!2026");
                    setError("");
                  }}
                >
                  <account.icon size={18} />
                  <span>
                    <strong>{account.name}</strong>
                    <small>{account.detail}</small>
                  </span>
                  {username === account.username && <Check size={14} />}
                </button>
              ))}
            </div>
          </details>{" "}
          <form onSubmit={submit} className="login-form">
            <details className="custom-login">
              <summary>Account credentials</summary>
              <label className="field">
                <span>Username</span>
                <input
                  name="username"
                  autoComplete="username"
                  required
                  value={username}
                  onChange={(e) => setUsername(e.target.value)}
                />
              </label>
              <label className="field">
                <span>Password</span>
                <input
                  name="password"
                  type="password"
                  autoComplete="current-password"
                  required
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                />
              </label>
            </details>
            <Notice>{error || message}</Notice>
            <BusyButton busy={busy} type="submit">
              {busy ? "Signing in…" : "Open workspace"}
            </BusyButton>
          </form>
          <div className="demo-note">
            <ShieldCheck size={17} />
            <p>
              These are fictional demo accounts. All use{" "}
              <code>ContextDemo!2026</code>. Your role controls access to every
              result.
            </p>
          </div>
          <a
            className="subtle-link"
            href="/docs"
            target="_blank"
            rel="noreferrer"
          >
            Open API documentation
          </a>
        </div>
      </section>
    </main>
  );
}

export default function App() {
  const [token, setToken] = useState(storedToken);
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(Boolean(token));
  const [message, setMessage] = useState("");
  const tokenRef = useRef(token);
  tokenRef.current = token;
  const logout = useCallback((reason = "") => {
    try {
      sessionStorage.removeItem("lore-token");
    } catch {
      /* An in-memory session still works. */
    }
    history.replaceState(null, "", location.pathname);
    setToken("");
    setUser(null);
    setMessage(reason);
    setLoading(false);
  }, []);
  const expired = useCallback(() => {
    // A response from a previous role must not log out a newly selected account.
    if (tokenRef.current === token)
      logout("Your session expired. Sign in again to continue.");
  }, [token, logout]);
  useEffect(() => {
    if (!token) return;
    const controller = new AbortController();
    setLoading(true);
    request("/api/auth/me", { token, signal: controller.signal })
      .then((result) => {
        if (!controller.signal.aborted) {
          setUser(result.data);
          setLoading(false);
        }
      })
      .catch((error) => {
        if (!controller.signal.aborted) logout(error.message);
      });
    return () => controller.abort();
  }, [token, logout]);
  function login(value) {
    try {
      sessionStorage.setItem("lore-token", value);
    } catch {
      /* Use memory when storage is blocked. */
    }
    setMessage("");
    setLoading(true);
    setToken(value);
  }
  if (loading)
    return (
      <div className="session-loading">
        <Logo />
        <LoaderCircle size={24} className="spin" />
        <p>Opening your workspace…</p>
      </div>
    );
  if (!user || !token) return <Login onLogin={login} message={message} />;
  return (
    <Dashboard
      key={token}
      user={user}
      token={token}
      onLogout={() => logout()}
      onExpired={expired}
    />
  );
}
