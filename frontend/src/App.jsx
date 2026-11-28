import Dashboard from "./Workspace";
import React, { useCallback, useEffect, useRef, useState } from "react";
import {
  Bot,
  ArrowUpRight,
  Check,
  Database,
  FileText,
  GitBranch,
  KeyRound,
  LoaderCircle,
  MessageSquareText,
  ShieldCheck,
  UserRound,
} from "lucide-react";
import { request } from "./api";
import { BusyButton, Logo, Notice } from "./components";

const DEMO_STAFF = "demo.staff";
const DEMO_PASSWORD = "ContextDemo!2026";

const ACCOUNTS = [
  {
    name: "Staff",
    username: DEMO_STAFF,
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

function Login({ onLogin, message, judgeDemo, production }) {
  const [username, setUsername] = useState(production ? "lore-admin" : DEMO_STAFF);
  const [password, setPassword] = useState(production ? "" : DEMO_PASSWORD);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  async function open(path, body, view) {
    setError("");
    setBusy(true);
    try {
      const result = await request(path, { method: "POST", body });
      if (view) history.replaceState(null, "", `#${view}`);
      onLogin(result.data.access_token);
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }
  function submit(event) {
    event.preventDefault();
    open("/api/auth/login", { username, password });
  }

  const credentials = (
    <>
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
    </>
  );

  return (
    <div className="login-page">
      <header className="login-header">
        <Logo />
        <a href="/docs" target="_blank" rel="noreferrer">
          API documentation <ArrowUpRight size={15} />
        </a>
      </header>
      <main className="login-layout">
        <section className="login-story" aria-labelledby="login-title">
          <div className="login-intro">
            <h1 id="login-title">The context behind the work.</h1>
            <p>
              Find decisions in Slack, GitHub, and project records. Follow the
              evidence to see how they came together.
            </p>
          </div>
          <div className="login-diagram" aria-hidden="true">
            <span className="diagram-node diagram-source">
              <MessageSquareText size={26} />
            </span>
            <span className="diagram-node diagram-hub">
              <GitBranch size={28} />
            </span>
            <span className="diagram-node diagram-record">
              <FileText size={25} />
            </span>
          </div>
        </section>
        <section className="login-form-side">
          <div className="login-form-wrap">
            <h2>Open Lore</h2>
            <p className="login-subtitle">
              {production
                ? "Sign in with your Lore account."
                : judgeDemo
                  ? "Choose Staff to ask questions or Admin to review sources and ownership."
                  : "Start as Staff to ask questions. Choose Admin to import data."}
            </p>
            {!production && (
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
                      if (judgeDemo) {
                        const role = account.name.toLowerCase();
                        open(`/api/auth/demo/${role}`, undefined, role === "admin" ? "data" : "ask");
                      } else {
                        setPassword(DEMO_PASSWORD);
                        setError("");
                      }
                    }}
                  >
                    <account.icon size={18} />
                    <span>
                      <strong>{account.name}</strong>
                      <small>{judgeDemo && account.name === "Admin" ? "Sources and ownership" : account.detail}</small>
                    </span>
                    {username === account.username && <Check size={14} />}
                  </button>
                ))}
              </div>
            )}
            {judgeDemo ? (
              <Notice>{error || message}</Notice>
            ) : (
              <>
                {!production && (
                  <details className="other-roles">
                    <summary>Test another access role</summary>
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
                  </details>
                )}
                <form onSubmit={submit} className="login-form">
                  {production ? credentials : (
                    <details className="custom-login">
                      <summary>Account credentials</summary>
                      {credentials}
                    </details>
                  )}
                  <Notice>{error || message}</Notice>
                  <BusyButton busy={busy} type="submit">
                    {busy ? "Signing in…" : "Open workspace"}
                  </BusyButton>
                </form>
                {!production && (
                  <div className="demo-note">
                    <ShieldCheck size={17} />
                    <p>
                      These are fictional demo accounts. All use{" "}
                      <code>ContextDemo!2026</code>. Your role controls access to
                      every result.
                    </p>
                  </div>
                )}
              </>
            )}
          </div>
        </section>
      </main>
    </div>
  );
}

export default function App() {
  const [token, setToken] = useState(storedToken);
  const [user, setUser] = useState(null);
  const [authMode, setAuthMode] = useState(null);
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
  const login = useCallback((value) => {
    try {
      sessionStorage.setItem("lore-token", value);
    } catch {
      /* Use memory when storage is blocked. */
    }
    setMessage("");
    setLoading(true);
    setToken(value);
  }, []);
  useEffect(() => {
    const controller = new AbortController();
    request("/api/auth/demo", { signal: controller.signal })
      .then(({ data }) => {
        if (!controller.signal.aborted) setAuthMode(data?.enabled ? "judge-demo" : data?.production === false ? "development" : "production");
      })
      .catch(() => {
        if (!controller.signal.aborted) setAuthMode("production");
      });
    return () => controller.abort();
  }, []);
  if (loading || authMode === null)
    return (
      <div className="session-loading">
        <Logo />
        <LoaderCircle size={24} className="spin" />
        <p>Opening your workspace…</p>
      </div>
    );
  if (!user || !token)
    return (
      <Login
        onLogin={login}
        message={message}
        judgeDemo={authMode === "judge-demo"}
        production={authMode === "production"}
      />
    );
  return (
    <Dashboard
      key={token}
      user={user}
      judgeDemo={authMode === "judge-demo"}
      token={token}
      onLogout={() => logout()}
      onExpired={expired}
    />
  );
}
