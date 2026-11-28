import DataGuide from "./DataGuide";
import React, { useCallback, useEffect, useRef, useState } from "react";
import {
  BookOpen,
  Bot,
  Check,
  Database,
  FileClock,
  GitBranch,
  KeyRound,
  Layers,
  LoaderCircle,
  LogOut,
  MessageSquareText,
  RefreshCw,
  ShieldCheck,
  Upload,
  UserRound,
} from "lucide-react";
import { request } from "./api";
import { BusyButton, Logo, Notice } from "./components";
import {
  AskPage,
  ContextPage,
  DecisionsPage,
  GraphPage,
  AdminPage,
} from "./pages";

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
            Choose a demo role to explore what each person can see.
          </p>
          <div className="account-grid">
            {ACCOUNTS.map((account) => (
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
          <form onSubmit={submit} className="login-form">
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

const PAGES = {
  sources: {
    label: "How data gets here",
    icon: Database,
    title: "From source to answer.",
    description: "Understand what Lore imports, stores, and retrieves.",
  },
  ask: {
    label: "Ask Lore",
    icon: MessageSquareText,
    title: "Find the context.",
    description:
      "Ask a question. Follow the evidence. Understand what still holds.",
  },
  decisions: {
    label: "Decisions",
    icon: FileClock,
    title: "Decisions, with history.",
    description:
      "Explore approved decisions, earlier versions, and the sources behind them.",
  },
  context: {
    label: "Agent context",
    icon: Bot,
    title: "Give your agent context.",
    description:
      "Preview the verified context an agent receives before taking action.",
  },
  graph: {
    label: "Knowledge graph",
    icon: GitBranch,
    title: "See the connections.",
    description: "Explore the relationships your account is allowed to access.",
  },
  admin: {
    label: "Data & ownership",
    icon: Upload,
    title: "Keep the memory current.",
    description:
      "Import source records and manage responsibilities that need attention.",
  },
};

function Dashboard({ user, token, onLogout, onExpired }) {
  const canRead = user.scopes.includes("knowledge:read");
  const [view, setView] = useState(canRead ? "ask" : "context");
  const [projects, setProjects] = useState([]);
  const [project, setProject] = useState("DEMO-PAYMENTS");
  const [summary, setSummary] = useState(null);
  const [connection, setConnection] = useState("checking");
  const [loadError, setLoadError] = useState("");
  const [revision, setRevision] = useState(0);
  const [refreshing, setRefreshing] = useState(false);
  const call = useCallback(
    async (path, options = {}) => {
      try {
        return await request(path, { ...options, token });
      } catch (e) {
        if (e.status === 401) onExpired();
        throw e;
      }
    },
    [token, onExpired],
  );
  useEffect(() => {
    const controller = new AbortController();
    setRefreshing(true);
    setLoadError("");
    async function load() {
      const results = await Promise.allSettled([
        request("/health", { signal: controller.signal }),
        ...(canRead
          ? [
              call("/api/projects?limit=100", { signal: controller.signal }),
              call("/api/dashboard/summary", { signal: controller.signal }),
            ]
          : []),
      ]);
      if (controller.signal.aborted) return;
      setConnection(results[0].status === "fulfilled" ? "online" : "offline");
      if (canRead) {
        if (results[1].status === "fulfilled")
          setProjects(results[1].value.data.items);
        if (results[2].status === "fulfilled")
          setSummary(results[2].value.data);
        const failure = results.slice(1).find((r) => r.status === "rejected");
        if (failure) setLoadError(failure.reason.message);
      } else
        setProjects(
          (user.project_ids || []).map((id) => ({
            project_id: id,
            name: id === "DEMO-PAYMENTS" ? "Payment service demo" : id,
          })),
        );
      setRefreshing(false);
    }
    load();
    return () => controller.abort();
  }, [call, canRead, revision, user.project_ids]);
  const current = PAGES[view];
  const props = { call, project, setProject, projects };
  return (
    <div className="workspace">
      <aside className="sidebar">
        <Logo />
        <div className="workspace-label">
          <span className="workspace-icon">
            <Layers size={16} />
          </span>
          <div>
            <strong>Testing workspace</strong>
            <span>Lore · INNOVEDAM 2026</span>
          </div>
        </div>
        <div className="nav-label">EXPLORE</div>
        <nav aria-label="Main navigation">
          {Object.entries(PAGES)
            .filter(
              ([key]) =>
                (canRead || key === "context" || key === "sources") &&
                (key !== "admin" || user.is_admin),
            )
            .map(([key, page]) => (
              <button
                key={key}
                className={view === key ? "active" : ""}
                aria-current={view === key ? "page" : undefined}
                onClick={() => setView(key)}
              >
                <page.icon size={18} />
                {page.label}
                {view === key && <span className="nav-active-mark" />}
              </button>
            ))}
        </nav>
        <div className="sidebar-bottom">
          <div className="sidebar-note">
            <BookOpen size={18} />
            <strong>Context with receipts.</strong>
            <p>Every answer is grounded in the records your role can access.</p>
          </div>
          <a href="/docs" target="_blank" rel="noreferrer">
            <CodeIcon />
            API documentation
          </a>
          <button
            className="account-footer"
            onClick={onLogout}
            title="Sign out to switch roles"
            aria-label="Sign out and switch role"
          >
            <span className="avatar">
              {user.is_agent ? <Bot size={20} /> : <UserRound size={20} />}
            </span>
            <span>
              <strong>{user.username}</strong>
              <small>
                {user.is_admin
                  ? "Administrator"
                  : user.is_agent
                    ? "Agent"
                    : user.viewer_role}
              </small>
            </span>
            <LogOut size={17} />
          </button>
        </div>
      </aside>
      <div className="workspace-main">
        <header className="topbar">
          <span className="breadcrumb">
            Workspace <span>/</span> <strong>{current.label}</strong>
          </span>
          <div className="topbar-right">
            <span className={`connection ${connection}`}>
              <span />
              {connection === "online"
                ? "API connected"
                : connection === "checking"
                  ? "Connecting…"
                  : "API unavailable"}
            </span>
            <span className="role-pill">
              <ShieldCheck size={14} />
              {user.viewer_role}
            </span>
          </div>
        </header>
        <main className="main-content">
          <div className="page-heading">
            <div>
              <span className="eyebrow">
                {view === "context"
                  ? "FOR AI AGENTS"
                  : view === "admin"
                    ? "WORKSPACE MANAGEMENT"
                    : "ORGANIZATIONAL MEMORY"}
              </span>
              <h1>{current.title}</h1>
              <p>{current.description}</p>
            </div>
            <button
              className="button refresh-button"
              onClick={() => setRevision((r) => r + 1)}
              disabled={refreshing}
              title="Refresh accessible projects and summary"
            >
              <RefreshCw size={16} className={refreshing ? "spin" : ""} />
              <span>Refresh</span>
            </button>
          </div>
          <Notice>{loadError}</Notice>
          {summary && view === "ask" && (
            <div className="stats">
              <div>
                <span>
                  <Database size={16} />
                  Accessible records
                </span>
                <strong>{summary.accessible_records.toLocaleString()}</strong>
                <small>Filtered for your role</small>
              </div>
              <div>
                <span>
                  <Layers size={16} />
                  Projects
                </span>
                <strong>{summary.accessible_projects}</strong>
                <small>Connected organizational memory</small>
              </div>
              <div>
                <span>
                  <ShieldCheck size={16} />
                  Current decisions
                </span>
                <strong>{summary.current_decisions}</strong>
                <small>
                  {summary.unresolved_conflicts
                    ? `${summary.unresolved_conflicts} unresolved conflicts`
                    : "Approved, effective decisions"}
                </small>
              </div>
            </div>
          )}
          {view === "sources" && <DataGuide />}
          {view === "ask" && <AskPage {...props} />}
          {view === "decisions" && (
            <DecisionsPage {...props} revision={revision} />
          )}
          {view === "context" && <ContextPage {...props} />}
          {view === "graph" && <GraphPage {...props} />}
          {view === "admin" && (
            <AdminPage {...props} onUpdated={() => setRevision((r) => r + 1)} />
          )}
          <footer className="content-footer">
            <span>Lore · Know the story behind the decision.</span>
            <span>Source permissions apply to every view.</span>
          </footer>
        </main>
      </div>
    </div>
  );
}

function CodeIcon() {
  return <span className="code-symbol">{"</>"}</span>;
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
