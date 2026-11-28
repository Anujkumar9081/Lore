import { useCallback, useEffect, useState } from "react";
import {
  Bot,
  ChevronDown,
  Database,
  FileSearch,
  GitBranch,
  LogOut,
  MessageSquareText,
  RefreshCw,
} from "lucide-react";
import { request } from "./api";
import { Logo, Notice } from "./components";
import {
  AskPage,
  ContextPage,
  DecisionsPage,
  GraphPage,
  AdminPage,
} from "./pages";
import DataGuide from "./DataGuide";
import Connections from "./Connections";
import SourceActivity from "./SourceActivity";
import ImportedQuestion from "./ImportedQuestion";

const SECTIONS = {
  slack: {
    label: "Slack",
    title: "Slack activity",
    description:
      "Read recent imported channel messages or find context for an agent.",
    icon: MessageSquareText,
  },
  github: {
    label: "GitHub",
    title: "GitHub activity",
    description:
      "Read recent imported repository discussions or find context for an agent.",
    icon: GitBranch,
  },
  ask: {
    label: "Ask a question",
    title: "What would you like to know?",
    description:
      "Read recent activity or find evidence from an imported repo or channel.",
    icon: MessageSquareText,
  },
  workbook: {
    label: "Workbook questions",
    title: "Ask about the workbook",
    description: "Test the sample decisions, history, and evidence.",
    icon: FileSearch,
  },
  challenge: {
    label: "Sample data",
    title: "Ask about the sample data",
    description:
      "Ask about the projects and decisions in the INNOVEDAM PS-01 dataset.",
    icon: FileSearch,
  },
  explore: {
    label: "Explore evidence",
    title: "Follow the evidence.",
    description: "Read decisions, their history, and the records behind them.",
    icon: FileSearch,
  },
  graph: {
    label: "Knowledge graph",
    title: "Knowledge graph",
    description: "See how decisions, people, and source records connect.",
    icon: GitBranch,
  },
  "workbook-graph": {
    label: "Knowledge graph",
    title: "Knowledge graph",
    description: "Explore the decisions and evidence in the PS-01 workbook.",
    icon: GitBranch,
  },
  "project-graph": {
    label: "Project graph",
    title: "Project graph",
    description:
      "Browse decisions and ownership for a project from the workbook.",
    icon: GitBranch,
  },
  data: {
    label: "Manage data",
    title: "Your data, in one place.",
    description: "See where information comes from and add records to Lore.",
    icon: Database,
  },
  "decision-context": {
    label: "Decision context",
    title: "Prepare decision context for an agent.",
    description:
      "Inspect approved decisions and constraints returned for a task.",
    icon: Bot,
  },
  context: {
    label: "Agent context",
    title: "Prepare context for an agent.",
    description: "Find evidence for an agent from an imported repo or channel.",
    icon: Bot,
  },
};

function DataWorkspace({
  user,
  judgeDemo,
  summary,
  onAsk,
  call,
  onUpdated,
  projects,
  project,
  setProject,
  connectionProvider,
  onImported,
}) {
  const [tab, setTab] = useState(
    connectionProvider ? "connections" : "overview",
  );
  const canManage = user.is_admin && !judgeDemo;
  const [health, setHealth] = useState(null);
  useEffect(() => {
    const controller = new AbortController();
    request("/ready", { signal: controller.signal })
      .then((r) => setHealth(r.data))
      .catch(() => {
        if (!controller.signal.aborted) setHealth({ status: "unavailable" });
      });
    return () => controller.abort();
  }, []);
  return (
    <>
      <div className="workspace-tabs" aria-label="Data views">
        {[
          ["overview", "Sources"],
          ...(canManage ? [["import", "Import records"], ["connections", "Connections"]] : []),
          ...(user.is_admin ? [["ownership", "Ownership"]] : []),
          ["guide", "How data gets here"],
        ].map(([key, label]) => (
          <button
            key={key}
            aria-pressed={tab === key}
            onClick={() => setTab(key)}
          >
            {label}
          </button>
        ))}
      </div>
      {tab === "overview" && (
        <div className="data-overview">
          <section className="panel source-summary">
            <div>
              <span className="eyebrow">AVAILABLE TO YOUR ACCOUNT</span>
              <h2>
                {summary
                  ? `${summary.accessible_records.toLocaleString()} records across ${summary.accessible_projects} projects`
                  : "Access is controlled by your role"}
              </h2>
              <p>
                Lore answers from records stored in your workspace. A question
                does not fetch new data from external apps.
              </p>
            </div>
            <button className="button button-primary" onClick={onAsk}>
              Ask about these records
            </button>
          </section>
          <section className="panel source-directory">
            <div className="source-row">
              <div>
                <h3>Excel workbook & submitted records</h3>
                <p>
                  Documents, messages, meeting notes, tasks, people, and
                  projects imported into Lore.
                </p>
              </div>
              <span className="source-badge available">Import supported</span>
              {canManage ? (
                <button className="button" onClick={() => setTab("import")}>
                  Import a workbook
                </button>
              ) : (
                <span className="muted small">{judgeDemo ? "Sample records" : "An Admin can add records."}</span>
              )}
            </div>
            {["Slack", "GitHub", "Google Docs", "Live meetings"].map((name) => (
              <div className="source-row" key={name}>
                <div>
                  <h3>{name}</h3>
                  <p>
                    {name === "Live meetings"
                      ? "Meeting notes can be imported. Recording and transcription are not available."
                      : ["Slack", "GitHub"].includes(name)
                        ? "An Admin can import a recent batch under Connections."
                        : "Automatic fetching is not available in this version."}
                  </p>
                </div>
                <span className="source-badge">
                  {["Slack", "GitHub"].includes(name)
                    ? "On-demand import"
                    : "Not connected"}
                </span>
              </div>
            ))}
          </section>
          {canManage && (
            <button className="button" onClick={() => setTab("connections")}>
              Open Slack and GitHub connections
            </button>
          )}
          <p className="data-next-step">
            New here?{" "}
            <button className="text-button" onClick={() => setTab("guide")}>
              See how an imported record becomes an answer
            </button>
            .
          </p>
          <details className="technical-details">
            <summary>Database status</summary>
            {!health ? (
              <p>Checking database connections…</p>
            ) : health.status !== "ready" ? (
              <Notice>
                Database readiness check failed. Check that the database
                services are running.
              </Notice>
            ) : (
              <p>
                {health.database === "postgresql" ? "PostgreSQL" : "SQLite"}{" "}
                connected ·{" "}
                {health.graph === "ready"
                  ? "Neo4j ready"
                  : "Graph uses local SQL records"}
                .
              </p>
            )}
          </details>
        </div>
      )}
      {tab === "guide" && <DataGuide />}
      {tab === "connections" && user.is_admin && (
        <Connections
          onlyProvider={connectionProvider}
          onImported={onImported}
          {...{ call, projects, project, setProject, onUpdated }}
        />
      )}
      {["import", "ownership"].includes(tab) && user.is_admin && (
        <>
          <div className="section-guidance">
            <strong>
              {tab === "import"
                ? "Add records, then ask about them."
                : judgeDemo ? "Review who is responsible." : "Update who is responsible."}
            </strong>
            <p>
              {tab === "import"
                ? "Choose a workbook, import it, and review the result. Your existing records stay available."
                : judgeDemo
                  ? "Review missing and inactive owners in the sample workspace."
                  : "Review missing owners first. Changes here update the backend and create an audit event."}
            </p>
          </div>
          <AdminPage
            key={tab}
            mode={tab}
            readOnly={judgeDemo}
            call={call}
            onUpdated={onUpdated}
            onAsk={onAsk}
          />
        </>
      )}
    </>
  );
}

export default function Workspace({ user, judgeDemo, token, onLogout, onExpired }) {
  const canRead = user.scopes.includes("knowledge:read");
  const allowed = canRead
    ? [
        "slack",
        "github",
        "ask",
        "workbook",
        "challenge",
        "graph",
        "workbook-graph",
        "project-graph",
        "explore",
        "data",
        "context",
        "decision-context",
      ]
    : ["context", "data", "decision-context"];
  const initial = () =>
    allowed.includes(location.hash.slice(1))
      ? location.hash.slice(1)
      : canRead
        ? "ask"
        : "context";
  const [view, setView] = useState(initial);
  const [graphFocus, setGraphFocus] = useState(null);
  const [agentSource, setAgentSource] = useState("");
  const [connectionProvider, setConnectionProvider] = useState(null);
  const [project, setProject] = useState("DEMO-PAYMENTS");
  const [projects, setProjects] = useState([]);
  const [workbookProject, setWorkbookProject] = useState("P001");
  const [workbookProjects, setWorkbookProjects] = useState([]);
  const [summary, setSummary] = useState(null);
  const [error, setError] = useState("");
  const [revision, setRevision] = useState(0);
  const [busy, setBusy] = useState(false);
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
    const change = () => setView(initial());
    window.addEventListener("hashchange", change);
    return () => window.removeEventListener("hashchange", change);
  }, [canRead]);
  function navigate(next) {
    setView(next);
    location.hash = next;
    window.scrollTo({ top: 0 });
  }
  useEffect(() => {
    const controller = new AbortController();
    setBusy(true);
    setError("");
    if (!canRead) {
      setProjects(
        (user.project_ids || []).map((id) => ({ project_id: id, name: id })),
      );
      setBusy(false);
      return () => controller.abort();
    }
    Promise.all([
      call("/api/projects?limit=100", { signal: controller.signal }),
      call("/api/dashboard/summary", { signal: controller.signal }),
    ])
      .then(([p, s]) => {
        if (!controller.signal.aborted) {
          setProjects(p.data.items);
          setSummary(s.data);
        }
      })
      .catch((e) => {
        if (!controller.signal.aborted) setError(e.message);
      })
      .finally(() => {
        if (!controller.signal.aborted) setBusy(false);
      });
    return () => controller.abort();
  }, [call, canRead, revision, user.project_ids]);
  const usesWorkbookProjects = ["challenge", "workbook-graph"].includes(view);
  useEffect(() => {
    if (!usesWorkbookProjects) return;
    const controller = new AbortController();
    call("/api/projects?workbook_only=true&limit=100", {
      signal: controller.signal,
    })
      .then(({ data }) => {
        if (!controller.signal.aborted) setWorkbookProjects(data.items);
      })
      .catch((e) => {
        if (!controller.signal.aborted) setError(e.message);
      });
    return () => controller.abort();
  }, [call, usesWorkbookProjects, revision]);
  const props = { call, project, setProject, projects };
  const current = SECTIONS[view];
  const navKeys = canRead
    ? ["ask", "slack", "github", "graph", "data"]
    : ["context", "data"];
  return (
    <div className="workspace">
      <header className="workspace-header">
        <div className="header-inner">
          <Logo />
          <nav className="workspace-nav" aria-label="Main navigation">
            {navKeys.map((key) => {
              const page = SECTIONS[key];
              const selected =
                view === key ||
                (key === "ask" && view === "challenge") ||
                (key === "graph" && view === "workbook-graph");
              return (
                <button
                  key={key}
                  className={selected ? "active" : ""}
                  aria-current={selected ? "page" : undefined}
                  onClick={() => {
                    setGraphFocus(null);
                    setConnectionProvider(null);
                    navigate(key);
                  }}
                >
                  <page.icon size={19} />
                  {page.label}
                </button>
              );
            })}
          </nav>
          <div className="header-actions">
            <details className="tools-menu">
              <summary>
                More tools <ChevronDown size={14} />
              </summary>
              <div
                className="tools-list"
                onClick={(event) => {
                  if (event.target.closest("button, a")) {
                    event.currentTarget.parentElement.open = false;
                  }
                }}
              >
                {canRead && (
                  <>
                    <button
                      className="text-button"
                      onClick={() => navigate("workbook")}
                    >
                      Workbook questions
                    </button>
                    <button
                      className="text-button"
                      onClick={() => navigate("explore")}
                    >
                      Explore evidence
                    </button>
                    <button
                      className="text-button"
                      onClick={() => navigate("project-graph")}
                    >
                      Project graph
                    </button>
                  </>
                )}
                {canRead && (
                  <button
                    className="text-button"
                    onClick={() => navigate("context")}
                  >
                    <Bot size={16} />
                    Agent context
                  </button>
                )}
                <a href="/docs" target="_blank" rel="noreferrer">
                  API documentation
                </a>
              </div>
            </details>
            <button
              className="account-switch"
              onClick={onLogout}
              aria-label={judgeDemo ? "Switch demo role" : "Sign out and switch role"}
              title={judgeDemo ? "Switch demo role" : "Sign out and switch role"}
            >
              <span>{user.username}</span>
              <LogOut size={16} />
            </button>
          </div>
        </div>
      </header>
      <main className="main-content">
        <div className="page-heading">
          <div>
            <h1>{current.title}</h1>
            <p>{current.description}</p>
          </div>
          {view === "data" && (
            <button
              className="button"
              disabled={busy}
              onClick={() => setRevision((r) => r + 1)}
            >
              <RefreshCw size={16} />
              Refresh
            </button>
          )}
        </div>
        <Notice>{error}</Notice>
        {["ask", "challenge"].includes(view) && (
          <div className="workspace-tabs" aria-label="Question sources">
            <button
              aria-pressed={view === "ask"}
              onClick={() => navigate("ask")}
            >
              Slack &amp; GitHub
            </button>
            <button
              aria-pressed={view === "challenge"}
              onClick={() => navigate("challenge")}
            >
              Sample data
            </button>
          </div>
        )}
        {["graph", "workbook-graph"].includes(view) && (
          <div className="workspace-tabs" aria-label="Graph sources">
            <button
              aria-pressed={view === "graph"}
              onClick={() => navigate("graph")}
            >
              Slack &amp; GitHub
            </button>
            <button
              aria-pressed={view === "workbook-graph"}
              onClick={() => navigate("workbook-graph")}
            >
              Sample data
            </button>
          </div>
        )}
        {canRead && (
          <div hidden={view !== "workbook"}>
            <AskPage
              {...props}
              onExplore={() => navigate("project-graph")}
              onData={() => navigate("data")}
            />
          </div>
        )}
        {canRead && (
          <div hidden={view !== "ask"}>
            <ImportedQuestion
              call={call}
              active={view === "ask"}
              revision={revision}
              onData={() => navigate("data")}
              onWorkbook={() => navigate("workbook")}
              onAgent={(source) => {
                setAgentSource(source);
                navigate("context");
              }}
              onGraph={(id) => {
                setGraphFocus(id);
                navigate("graph");
              }}
            />
          </div>
        )}
        {canRead && (
          <div hidden={view !== "challenge"}>
            <AskPage
              call={call}
              project={workbookProject}
              setProject={setWorkbookProject}
              projects={workbookProjects}
              workbookOnly
              onExplore={() => navigate("workbook-graph")}
              onData={() => navigate("data")}
            />
          </div>
        )}
        {view === "explore" && <DecisionsPage {...props} revision={revision} />}
        {view === "graph" && (
          <GraphPage
            key={graphFocus || "overview"}
            {...props}
            focusId={graphFocus}
          />
        )}
        {view === "workbook-graph" && (
          <GraphPage
            call={call}
            project={workbookProject}
            setProject={setWorkbookProject}
            projects={workbookProjects}
            startInProject
            workbookOnly
          />
        )}
        {view === "project-graph" && <GraphPage {...props} startInProject />}
        {["slack", "github"].includes(view) && (
          <SourceActivity
            key={view}
            provider={view === "slack" ? "Slack" : "GitHub"}
            call={call}
            onGraph={(id) => {
              setGraphFocus(id);
              navigate("graph");
            }}
            onConnect={
              user.is_admin && !judgeDemo
                ? () => {
                    setConnectionProvider(view);
                    navigate("data");
                  }
                : undefined
            }
          />
        )}
        {view === "data" && (
          <DataWorkspace
            {...props}
            user={user}
            judgeDemo={judgeDemo}
            summary={summary}
            connectionProvider={connectionProvider}
            onImported={navigate}
            onUpdated={() => setRevision((r) => r + 1)}
            onAsk={() => navigate(canRead ? "ask" : "context")}
          />
        )}
        {view === "context" && (
          <ImportedQuestion
            key={agentSource || "agent"}
            call={call}
            active
            revision={revision}
            initialChoice={agentSource}
            agentMode
            canShare={user.is_admin && !judgeDemo}
            onData={() => navigate("data")}
            onWorkbook={() => navigate("decision-context")}
          />
        )}
        {view === "decision-context" && <ContextPage {...props} />}
        <footer className="content-footer">
          <span>Lore</span>
          <span>
            {user.is_admin
              ? "Admin workspace"
              : user.is_agent
                ? "Agent workspace"
                : `${user.viewer_role} workspace`}
          </span>
        </footer>
      </main>
    </div>
  );
}
