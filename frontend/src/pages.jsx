import React, { useEffect, useRef, useState } from "react";
import {
  Bot,
  CheckCircle2,
  Database,
  FileText,
  GitBranch,
  History,
  LoaderCircle,
  MessageSquareText,
  Search,
  ShieldCheck,
  Sparkles,
  Upload,
  Users,
  X,
} from "lucide-react";
import { asOfTimestamp, dateLabel, queryString } from "./api";
import {
  BusyButton,
  DateField,
  DecisionCard,
  Empty,
  EvidenceList,
  JsonInspector,
  Notice,
  Pagination,
  ProjectField,
  SectionTitle,
  Status,
  Timeline,
} from "./components";

function useRequest(call) {
  const [trace, setTrace] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const active = useRef(null);
  useEffect(() => () => active.current?.abort(), []);
  async function run(path, options = {}) {
    active.current?.abort();
    const controller = new AbortController();
    active.current = controller;
    setBusy(true);
    setError("");
    setTrace(null);
    try {
      const result = await call(path, {
        ...options,
        signal: controller.signal,
      });
      if (!controller.signal.aborted) setTrace(result);
      return controller.signal.aborted ? null : result;
    } catch (e) {
      if (!controller.signal.aborted) setError(e.message);
      return null;
    } finally {
      if (active.current === controller) setBusy(false);
    }
  }
  function reset() {
    active.current?.abort();
    setTrace(null);
    setError("");
    setBusy(false);
  }
  return { trace, busy, error, run, reset };
}

const SCENARIOS = [
  {
    title: "The current decision",
    description: "Why did payments choose CockroachDB?",
    icon: Database,
    project: "DEMO-PAYMENTS",
    question: "Why did the payment service select CockroachDB?",
    asOf: "",
  },
  {
    title: "A moment in the past",
    description: "Look back before the migration.",
    icon: History,
    project: "DEMO-PAYMENTS",
    question: "What database was approved for the payment service?",
    asOf: "2026-11-15T12:00",
  },
  {
    title: "The official dataset",
    description: "Understand Atlas checkout’s release window.",
    icon: FileText,
    project: "P001",
    question:
      "What is the current approved release window for Atlas checkout, and why did it change?",
    asOf: "2026-08-12T09:00",
  },
  {
    title: "Test your access",
    description: "Ask about a restricted demo topic.",
    icon: ShieldCheck,
    project: "DEMO-PAYMENTS",
    question: "What is the approved capacity budget?",
    asOf: "",
  },
];

export function AskPage({ call, projects, project, setProject }) {
  const [question, setQuestion] = useState(SCENARIOS[0].question);
  const [asOf, setAsOf] = useState("");
  const result = useRequest(call);
  const data = result.trace?.data;
  function choose(scenario) {
    setQuestion(scenario.question);
    setProject(scenario.project);
    setAsOf(scenario.asOf);
    result.reset();
  }
  async function submit(e) {
    e.preventDefault();
    await result.run("/api/knowledge/query", {
      method: "POST",
      body: {
        question,
        project_id: project || null,
        as_of: asOfTimestamp(asOf),
      },
    });
  }
  return (
    <>
      <div className="ask-layout">
        <section className="panel query-panel">
          <div className="panel-header">
            <span className="panel-icon">
              <MessageSquareText size={19} />
            </span>
            <div>
              <h2>What would you like to know?</h2>
              <p>Ask about a decision, its history, or who owns it.</p>
            </div>
          </div>
          <form onSubmit={submit}>
            <label className="sr-only" htmlFor="question">
              Your question
            </label>
            <textarea
              id="question"
              className="question-input"
              placeholder="Why did we choose this approach?"
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              required
              minLength={2}
              maxLength={4000}
              rows={4}
            />
            <div className="query-fields">
              <ProjectField
                projects={projects}
                value={project}
                onChange={setProject}
              />
              <DateField value={asOf} onChange={setAsOf} />
            </div>
            <div className="form-footer">
              <span>
                <ShieldCheck size={15} />
                Only evidence you can access.
              </span>
              <BusyButton busy={result.busy} type="submit">
                <Search size={17} />
                {result.busy ? "Finding context…" : "Ask Lore"}
              </BusyButton>
            </div>
          </form>
        </section>
        <aside className="scenario-panel">
          <span className="eyebrow">A FEW PLACES TO START</span>
          {SCENARIOS.map((s) => (
            <button
              key={s.title}
              className="scenario"
              onClick={() => choose(s)}
            >
              <span className="scenario-icon">
                <s.icon size={17} />
              </span>
              <span>
                <strong>{s.title}</strong>
                <small>{s.description}</small>
              </span>
            </button>
          ))}
        </aside>
      </div>
      <Notice>{result.error}</Notice>
      {result.busy && (
        <div className="loading-results" role="status">
          <LoaderCircle className="spin" size={22} />
          Checking authority, time, and accessible evidence…
        </div>
      )}
      {!data && !result.busy && !result.error && (
        <div className="answer-placeholder">
          <div className="placeholder-symbol">
            <Sparkles size={21} />
          </div>
          <div>
            <h3>The answer is only part of the story.</h3>
            <p>
              Ask a question to see the decision, the reasoning, and the records
              that support it.
            </p>
          </div>
        </div>
      )}
      {data && (
        <section className="results" aria-live="polite">
          <div className="result-heading">
            <h2>Your context</h2>
            <div>
              <Status value={data.resolution_status} />
              <span className="small muted">{result.trace.elapsed} ms</span>
            </div>
          </div>
          <div className="answer-box">
            <p className="answer-text">{data.answer}</p>
            {data.uncertainty.length > 0 && (
              <div className="uncertainty">
                <strong>What remains uncertain</strong>
                <ul>
                  {data.uncertainty.map((u, i) => (
                    <li key={i}>{u}</li>
                  ))}
                </ul>
              </div>
            )}
          </div>
          {data.relevant_decisions.length > 0 && (
            <>
              <SectionTitle count={data.relevant_decisions.length}>
                Relevant decisions
              </SectionTitle>
              <div className="decision-grid">
                {data.relevant_decisions.map((d) => (
                  <DecisionCard key={d.decision_id} decision={d} />
                ))}
              </div>
            </>
          )}
          {data.tasks?.length > 0 && (
            <>
              <SectionTitle count={data.tasks.length}>
                Pending responsibilities
              </SectionTitle>
              <div className="panel">
                <div className="table-scroll">
                  <table>
                    <thead>
                      <tr>
                        <th>Task</th>
                        <th>Status</th>
                        <th>Owner</th>
                        <th>Due</th>
                      </tr>
                    </thead>
                    <tbody>
                      {data.tasks.map((t) => (
                        <tr key={t.task_id}>
                          <td>
                            {t.title}
                            <small>{t.task_id}</small>
                          </td>
                          <td>
                            <Status value={t.status} />
                          </td>
                          <td>{t.owner_id || "Not recorded"}</td>
                          <td>{t.due_date || "Not recorded"}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            </>
          )}
          <div className="results-columns">
            <div>
              {data.evidence.length > 0 && (
                <>
                  <SectionTitle count={data.evidence.length}>
                    Supporting evidence
                  </SectionTitle>
                  <EvidenceList evidence={data.evidence} />
                </>
              )}
            </div>
            <div>
              {data.decision_history.length > 0 && (
                <>
                  <SectionTitle count={data.decision_history.length}>
                    Decision history
                  </SectionTitle>
                  <div className="panel timeline-panel">
                    <Timeline decisions={data.decision_history} />
                  </div>
                </>
              )}
              {data.authorized_conflicts.length > 0 && (
                <details className="conflict-details">
                  <summary>
                    {data.authorized_conflicts.length} conflicting or superseded
                    records
                  </summary>
                  {data.authorized_conflicts.map((c, i) => (
                    <div key={i}>
                      <strong>
                        {c.kind.replaceAll("_", " ").toLowerCase()}
                      </strong>
                      <p>{c.explanation}</p>
                      <span className="small muted">
                        {c.decision_ids.join(" · ")}
                      </span>
                    </div>
                  ))}
                </details>
              )}
            </div>
          </div>
          <JsonInspector trace={result.trace} filename="lore-answer.json" />
        </section>
      )}
    </>
  );
}

export function DecisionsPage({
  call,
  project,
  setProject,
  projects,
  revision,
}) {
  const [asOf, setAsOf] = useState("");
  const [includeHistory, setIncludeHistory] = useState(true);
  const [offset, setOffset] = useState(0);
  const [selected, setSelected] = useState(null);
  const [details, setDetails] = useState(null);
  const [detailError, setDetailError] = useState("");
  const result = useRequest(call);
  const limit = 20;
  useEffect(() => {
    result.run(
      `/api/decisions${queryString({ project_id: project, as_of: asOfTimestamp(asOf), include_history: includeHistory, offset, limit })}`,
    );
    setSelected(null);
    setDetails(null);
  }, [call, project, asOf, includeHistory, offset, revision]);
  useEffect(() => {
    if (!selected) return;
    const controller = new AbortController();
    setDetails(null);
    setDetailError("");
    const params = queryString({ as_of: asOfTimestamp(asOf), limit: 100 });
    Promise.all([
      call(
        `/api/decisions/${encodeURIComponent(selected.decision_id)}/evidence${queryString({ as_of: asOfTimestamp(asOf) })}`,
        { signal: controller.signal },
      ),
      call(
        `/api/decisions/${encodeURIComponent(selected.decision_id)}/history${params}`,
        { signal: controller.signal },
      ),
    ])
      .then(([evidence, history]) => {
        if (!controller.signal.aborted)
          setDetails({
            evidence: evidence.data.evidence,
            history: history.data.items,
            historyTotal: history.data.total,
          });
      })
      .catch((e) => {
        if (!controller.signal.aborted) setDetailError(e.message);
      });
    return () => controller.abort();
  }, [selected, call, asOf]);
  return (
    <>
      <div className="panel filter-panel">
        <ProjectField
          projects={projects}
          value={project}
          onChange={(p) => {
            setProject(p);
            setOffset(0);
          }}
        />
        <DateField
          value={asOf}
          onChange={(v) => {
            setAsOf(v);
            setOffset(0);
          }}
        />
        <label className="checkbox-field">
          <input
            type="checkbox"
            checked={includeHistory}
            onChange={(e) => {
              setIncludeHistory(e.target.checked);
              setOffset(0);
            }}
          />
          Include proposals & history
        </label>
      </div>
      <Notice>{result.error}</Notice>
      <div className="panel decision-table">
        {result.busy ? (
          <div className="loading-results">
            <LoaderCircle className="spin" size={20} />
            Loading decisions…
          </div>
        ) : !result.trace?.data.items.length ? (
          <Empty title="No accessible decisions">
            Try a different project or date. Your role may not have access to
            its evidence.
          </Empty>
        ) : (
          <>
            <div className="table-scroll">
              <table>
                <thead>
                  <tr>
                    <th>Decision</th>
                    <th>Status</th>
                    <th>Effective from · IST</th>
                    <th>Evidence</th>
                  </tr>
                </thead>
                <tbody>
                  {result.trace.data.items.map((d) => (
                    <tr
                      key={d.decision_id}
                      className={
                        selected?.decision_id === d.decision_id
                          ? "row-selected"
                          : ""
                      }
                    >
                      <td>
                        <button
                          className="row-button"
                          onClick={() => setSelected(d)}
                        >
                          <strong>{d.selected_value}</strong>
                          <span>
                            {d.topic} · {d.decision_id}
                          </span>
                        </button>
                      </td>
                      <td>
                        <Status value={d.status} />
                      </td>
                      <td className="small">{dateLabel(d.valid_from)}</td>
                      <td>
                        <button
                          className="text-button"
                          onClick={() => setSelected(d)}
                        >
                          {d.source_ids.length} sources
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <Pagination
              total={result.trace.data.total}
              offset={offset}
              limit={limit}
              busy={result.busy}
              onChange={setOffset}
            />
          </>
        )}
      </div>
      {selected && (
        <section className="decision-detail">
          <div className="result-heading">
            <h2>Decision detail</h2>
            <button
              className="icon-button"
              onClick={() => setSelected(null)}
              aria-label="Close decision detail"
            >
              <X size={20} />
            </button>
          </div>
          <DecisionCard decision={selected} />
          <div className="owner-meta">
            <span>
              Owner: <strong>{selected.owner_id || "Not recorded"}</strong>
            </span>
            <span>
              Approver:{" "}
              <strong>{selected.approved_by || "Not recorded"}</strong>
            </span>
          </div>
          <Notice>{detailError}</Notice>
          {!details && !detailError && (
            <div className="loading-results">
              <LoaderCircle className="spin" size={20} />
              Loading original evidence…
            </div>
          )}
          {details && (
            <div className="results-columns">
              <div>
                <SectionTitle count={details.evidence.length}>
                  Original evidence
                </SectionTitle>
                <EvidenceList evidence={details.evidence} />
              </div>
              <div>
                <SectionTitle count={details.historyTotal}>
                  History for this topic
                </SectionTitle>
                <div className="panel timeline-panel">
                  <Timeline decisions={details.history} />
                  {details.historyTotal > details.history.length && (
                    <p className="small muted">
                      Showing the first {details.history.length} records. Use
                      the paginated API for the remaining history.
                    </p>
                  )}
                </div>
              </div>
            </div>
          )}
        </section>
      )}
      <JsonInspector trace={result.trace} filename="lore-decisions.json" />
    </>
  );
}

export function ContextPage({ call, project, setProject, projects }) {
  const [task, setTask] = useState(
    "Modify the payment service database architecture.",
  );
  const [asOf, setAsOf] = useState("");
  const [limit, setLimit] = useState(10);
  const [maxBytes, setMaxBytes] = useState(60000);
  const result = useRequest(call);
  const data = result.trace?.data;
  async function submit(e) {
    e.preventDefault();
    await result.run("/api/context/retrieve", {
      method: "POST",
      body: {
        task,
        project_id: project || null,
        as_of: asOfTimestamp(asOf),
        context_limit: Number(limit),
        max_bytes: Number(maxBytes),
      },
    });
  }
  return (
    <>
      <section className="panel query-panel">
        <div className="panel-header">
          <span className="panel-icon">
            <Bot size={19} />
          </span>
          <div>
            <h2>What is the agent working on?</h2>
            <p>Uses the same context service as Lore’s MCP tools.</p>
          </div>
        </div>
        <form onSubmit={submit}>
          <label className="sr-only" htmlFor="agent-task">
            Agent task
          </label>
          <textarea
            id="agent-task"
            className="question-input"
            value={task}
            onChange={(e) => setTask(e.target.value)}
            minLength={2}
            maxLength={4000}
            required
            rows={3}
          />
          <div className="query-fields">
            <ProjectField
              projects={projects}
              value={project}
              onChange={setProject}
            />
            <DateField value={asOf} onChange={setAsOf} />
          </div>
          <div className="context-limits">
            <label className="field">
              <span>Maximum decisions</span>
              <input
                type="number"
                min="1"
                max="100"
                required
                value={limit}
                onChange={(e) => setLimit(e.target.value)}
              />
            </label>
            <label className="field">
              <span>Packet budget · bytes</span>
              <input
                type="number"
                min="2048"
                max="200000"
                required
                value={maxBytes}
                onChange={(e) => setMaxBytes(e.target.value)}
              />
            </label>
            <p>
              Reduce the budget to test how the backend handles truncated
              context.
            </p>
          </div>
          <div className="form-footer">
            <span>
              <ShieldCheck size={15} />
              Uses your current account’s permissions.
            </span>
            <BusyButton busy={result.busy} type="submit">
              <Bot size={17} />
              {result.busy ? "Preparing context…" : "Retrieve context"}
            </BusyButton>
          </div>
        </form>
      </section>
      <Notice>{result.error}</Notice>
      {data ? (
        <section className="results">
          <div className="result-heading">
            <h2>Verified context packet</h2>
            <Status value={data.resolution_status} />
          </div>
          {data.truncated && (
            <Notice tone="info">
              This packet was truncated to fit the requested limits. Check the
              unresolved questions before acting.
            </Notice>
          )}
          {data.current_decisions.length > 0 && (
            <div className="decision-grid">
              {data.current_decisions.map((d) => (
                <DecisionCard decision={d} key={d.decision_id} />
              ))}
            </div>
          )}
          {!data.current_decisions.length && (
            <Empty title="No approved context returned">
              The backend could not provide an approved decision within this
              account’s access and the requested limits.
            </Empty>
          )}
          <div className="results-columns">
            <div>
              <SectionTitle count={data.constraints.length}>
                Constraints to preserve
              </SectionTitle>
              <div className="panel constraint-panel">
                {data.constraints.length ? (
                  data.constraints.map((c, i) => (
                    <p key={i}>
                      <ShieldCheck size={18} />
                      {c}
                    </p>
                  ))
                ) : (
                  <p className="muted">
                    No explicit constraints were returned.
                  </p>
                )}
              </div>
              <SectionTitle count={data.unresolved_questions.length}>
                Unresolved questions
              </SectionTitle>
              <div className="panel constraint-panel">
                {data.unresolved_questions.length ? (
                  <ul>
                    {data.unresolved_questions.map((q, i) => (
                      <li key={i}>{q}</li>
                    ))}
                  </ul>
                ) : (
                  <p className="muted">
                    No unresolved questions were reported.
                  </p>
                )}
              </div>
            </div>
            <div>
              <SectionTitle count={data.evidence.length}>
                Packet evidence
              </SectionTitle>
              <EvidenceList evidence={data.evidence} />
            </div>
          </div>
          <JsonInspector
            trace={result.trace}
            filename="lore-agent-context.json"
          />
        </section>
      ) : (
        !result.busy && (
          <Empty title="Context before action">
            Describe a task to inspect its approved decisions, constraints, and
            evidence.
          </Empty>
        )
      )}
    </>
  );
}

const NODE_COLORS = {
  Project: "#155d50",
  Decision: "#167357",
  Proposal: "#a87519",
  DecisionTopic: "#526ca2",
  Employee: "#835fa8",
  Document: "#567785",
  Message: "#567785",
  Meeting: "#567785",
  Task: "#567785",
  Reason: "#8c6648",
  Constraint: "#8c6648",
};
function graphLayout(nodes) {
  const group = (label) =>
    label === "Project"
      ? 0
      : label === "DecisionTopic"
        ? 1
        : ["Decision", "Proposal"].includes(label)
          ? 2
          : ["Employee", "Reason", "Constraint"].includes(label)
            ? 4
            : 3;
  const columns = Array.from({ length: 5 }, () => []);
  nodes.forEach((node) => columns[group(node.label)].push(node));
  const height = Math.max(
    440,
    Math.max(...columns.map((c) => c.length)) * 65 + 75,
  );
  const positions = new Map();
  columns.forEach((column, i) =>
    column.forEach((node, j) =>
      positions.set(node.id, {
        x: 20 + i * 218,
        y: 40 + j * 65 + (height - 80 - column.length * 65) / 2,
      }),
    ),
  );
  return { positions, height };
}

export function GraphPage({ call, project, setProject, projects }) {
  const result = useRequest(call);
  const [selected, setSelected] = useState(null);
  const data = result.trace?.data;
  const layout = data ? graphLayout(data.nodes) : null;
  async function load(e) {
    e?.preventDefault();
    setSelected(null);
    await result.run(
      project
        ? `/api/projects/${encodeURIComponent(project)}/graph?limit=80`
        : "/api/graph?limit=80",
    );
  }
  return (
    <>
      <form className="panel filter-panel graph-filter" onSubmit={load}>
        <ProjectField
          projects={projects}
          value={project}
          onChange={setProject}
        />
        <p className="muted">
          Current accessible relationships, limited to 80 nodes.
        </p>
        <BusyButton busy={result.busy} type="submit">
          <GitBranch size={17} />
          {result.busy ? "Loading graph…" : "Load graph"}
        </BusyButton>
      </form>
      <Notice>{result.error}</Notice>
      {data?.truncated && (
        <Notice tone="info">
          This graph was limited in size. Select a node and explore its
          neighbors for a closer view.
        </Notice>
      )}
      {data?.nodes.length ? (
        <>
          <div className="graph-meta">
            <span>
              {data.nodes.length} nodes · {data.edges.length} relationships
            </span>
            <span>
              {data.storage === "neo4j"
                ? "Neo4j traversal"
                : "Authorized SQL projection"}
            </span>
          </div>
          <div className="panel graph-panel">
            <div className="graph-canvas">
              <svg
                viewBox={`0 0 1100 ${layout.height}`}
                width="1100"
                height={layout.height}
                aria-label="Authorized knowledge graph"
              >
                <g>
                  {data.edges.map((edge) => {
                    const a = layout.positions.get(edge.source),
                      b = layout.positions.get(edge.target);
                    if (!a || !b) return null;
                    const active =
                      selected &&
                      [edge.source, edge.target].includes(selected.id);
                    return (
                      <path
                        key={edge.id}
                        d={`M${a.x + 90},${a.y + 20} C${a.x + 140},${a.y + 20} ${b.x + 40},${b.y + 20} ${b.x + 90},${b.y + 20}`}
                        fill="none"
                        stroke={active ? "#27866e" : "#dce3e5"}
                        strokeWidth={active ? 2 : 1}
                        opacity={selected && !active ? 0.25 : 1}
                      >
                        <title>
                          {edge.relation}: {edge.source} → {edge.target}
                        </title>
                      </path>
                    );
                  })}
                </g>
                <g>
                  {data.nodes.map((node) => {
                    const p = layout.positions.get(node.id);
                    const color = NODE_COLORS[node.label] || "#657982";
                    return (
                      <g
                        key={node.id}
                        transform={`translate(${p.x},${p.y})`}
                        onClick={() => setSelected(node)}
                        onKeyDown={(e) => {
                          if (e.key === "Enter" || e.key === " ") {
                            e.preventDefault();
                            setSelected(node);
                          }
                        }}
                        tabIndex="0"
                        role="button"
                        aria-label={`${node.label}: ${node.name}`}
                        className="graph-node"
                      >
                        <title>
                          {node.name} · {node.id}
                        </title>
                        <rect
                          width="180"
                          height="42"
                          rx="8"
                          fill={selected?.id === node.id ? "#e6f3ed" : "#fff"}
                          stroke={
                            selected?.id === node.id ? "#126955" : "#d9e1e3"
                          }
                          strokeWidth={selected?.id === node.id ? 2 : 1}
                        />
                        <circle cx="12" cy="14" r="3" fill={color} />
                        <text x="22" y="18" className="graph-node-label">
                          {node.name.length > 20
                            ? `${node.name.slice(0, 19)}…`
                            : node.name}
                        </text>
                        <text x="12" y="32" className="graph-node-id">
                          {node.id.length > 24
                            ? `${node.id.slice(0, 23)}…`
                            : node.id}
                        </text>
                      </g>
                    );
                  })}
                </g>
              </svg>
            </div>
            <div className="graph-legend">
              {[...new Set(data.nodes.map((n) => n.label))].map((label) => (
                <span key={label}>
                  <i style={{ background: NODE_COLORS[label] || "#657982" }} />
                  {label}
                </span>
              ))}
            </div>
          </div>
          {selected && (
            <div className="panel node-detail">
              <div>
                <span className="eyebrow">{selected.label}</span>
                <h3>{selected.name}</h3>
                <p className="small muted">{selected.id}</p>
                <div className="source-tags">
                  {selected.source_ids.map((id) => (
                    <span key={id}>{id}</span>
                  ))}
                </div>
              </div>
              <button
                className="button"
                onClick={async () => {
                  const id = selected.id;
                  setSelected(null);
                  await result.run(
                    `/api/graph/entity/${encodeURIComponent(id)}?depth=2&limit=80`,
                  );
                }}
              >
                <GitBranch size={16} />
                Explore neighbors
              </button>
            </div>
          )}
          <JsonInspector trace={result.trace} filename="lore-graph.json" />
        </>
      ) : (
        !result.busy && (
          <Empty
            title={
              data
                ? "No accessible graph nodes"
                : "A connected view of your knowledge"
            }
          >
            {data
              ? "This account has no accessible records for the selected project."
              : "Choose a project and load its graph. Select a node to see its provenance."}
          </Empty>
        )
      )}
    </>
  );
}

const SAMPLE_RECORD = {
  records: [
    {
      id: "UI-PROPOSAL-001",
      kind: "document",
      project_id: "DEMO-PAYMENTS",
      title: "Frontend test: unapproved database suggestion",
      body: "An employee suggests PostgreSQL. This proposal is not approved.",
      status: "UNAPPROVED",
      visibility: "Internal",
      timestamp: "2026-11-28T12:00:00+05:30",
      decision: {
        topic: "database selection",
        selected_value: "PostgreSQL",
        owner_id: "DEMO-OWNER",
      },
    },
  ],
};

export function AdminPage({ call, onUpdated }) {
  const [tab, setTab] = useState("import");
  const [file, setFile] = useState(null);
  const [json, setJson] = useState(JSON.stringify(SAMPLE_RECORD, null, 2));
  const [validation, setValidation] = useState("");
  const result = useRequest(call);
  async function upload(e) {
    e.preventDefault();
    setValidation("");
    if (!file) {
      setValidation("Choose a participant workbook first.");
      return;
    }
    if (file.size > 5000000) {
      setValidation("Choose an .xlsx workbook smaller than 5 MB.");
      return;
    }
    const form = new FormData();
    form.append("file", file);
    const r = await result.run("/api/ingestion/upload", {
      method: "POST",
      body: form,
    });
    if (r) onUpdated();
  }
  async function ingest(e) {
    e.preventDefault();
    setValidation("");
    let parsed;
    try {
      parsed = JSON.parse(json);
    } catch {
      setValidation(
        "This is not valid JSON. Check quotes, commas, and brackets.",
      );
      return;
    }
    const r = await result.run("/api/ingestion/records", {
      method: "POST",
      body: parsed,
    });
    if (r) onUpdated();
  }
  return (
    <>
      <div className="segmented">
        <button
          className={tab === "import" ? "selected" : ""}
          onClick={() => setTab("import")}
        >
          <Upload size={16} />
          Import records
        </button>
        <button
          className={tab === "ownership" ? "selected" : ""}
          onClick={() => setTab("ownership")}
        >
          <Users size={16} />
          Ownership
        </button>
      </div>
      {tab === "ownership" ? (
        <OwnershipPage call={call} onUpdated={onUpdated} />
      ) : (
        <>
          <div className="import-layout">
            <section className="panel padded-panel">
              <div className="panel-header">
                <span className="panel-icon">
                  <Upload size={19} />
                </span>
                <div>
                  <h2>Import a workbook</h2>
                  <p>Upload the participant .xlsx file.</p>
                </div>
              </div>
              <form onSubmit={upload}>
                <label className="upload-zone">
                  <FileText size={30} />
                  <strong>
                    {file ? file.name : "Choose an Excel workbook"}
                  </strong>
                  <span>
                    {file
                      ? `${Math.round(file.size / 1024)} KB selected`
                      : ".xlsx · up to 5 MB"}
                  </span>
                  <input
                    type="file"
                    aria-label="Participant workbook"
                    accept=".xlsx"
                    onChange={(e) => setFile(e.target.files[0] || null)}
                  />
                </label>
                <p className="small muted">
                  Re-importing the same file reports duplicates without creating
                  extra records.
                </p>
                <BusyButton type="submit" busy={result.busy}>
                  <Upload size={16} />
                  Import workbook
                </BusyButton>
              </form>
            </section>
            <section className="panel padded-panel">
              <div className="panel-header">
                <span className="panel-icon">
                  <Database size={19} />
                </span>
                <div>
                  <h2>Add source records</h2>
                  <p>Test incremental ingestion with a JSON batch.</p>
                </div>
              </div>
              <form onSubmit={ingest}>
                <label className="sr-only" htmlFor="record-json">
                  Record batch JSON
                </label>
                <textarea
                  id="record-json"
                  className="json-input"
                  value={json}
                  onChange={(e) => setJson(e.target.value)}
                  spellCheck="false"
                  rows={13}
                  required
                />
                <p className="small muted">
                  The example adds an unapproved proposal. Submitting writes to
                  your local dataset.
                </p>
                <BusyButton type="submit" busy={result.busy}>
                  <Database size={16} />
                  Import records
                </BusyButton>
              </form>
            </section>
          </div>
          <Notice>{validation || result.error}</Notice>
          {result.trace && (
            <section className="panel import-result">
              <div className="result-heading">
                <h2>Import result</h2>
                <Status value={result.trace.data.status} />
              </div>
              <div className="import-counts">
                {Object.entries(result.trace.data.counts).map(
                  ([key, value]) => (
                    <div key={key}>
                      <strong>{value}</strong>
                      <span>{key}</span>
                    </div>
                  ),
                )}
              </div>
              <p className="small muted">Job ID: {result.trace.data.job_id}</p>
              {result.trace.data.issues.length > 0 && (
                <Notice tone="info">
                  Some rows need attention. Inspect the response below for row
                  numbers and validation details.
                </Notice>
              )}
            </section>
          )}
          <JsonInspector
            trace={result.trace}
            filename="lore-ingestion-job.json"
          />
        </>
      )}
    </>
  );
}

function OwnershipPage({ call, onUpdated }) {
  const [offset, setOffset] = useState(0);
  const [revision, setRevision] = useState(0);
  const [entity, setEntity] = useState("DEC-DEMO-D2");
  const [owner, setOwner] = useState("DEMO-NEW-OWNER");
  const [reason, setReason] = useState(
    "Testing a documented ownership handover.",
  );
  const [employee, setEmployee] = useState("DEMO-OWNER");
  const [active, setActive] = useState(false);
  const list = useRequest(call);
  const mutation = useRequest(call);
  useEffect(() => {
    list.run(`/api/ownership/orphaned?offset=${offset}&limit=10`);
  }, [call, offset, revision]);
  async function reassign(e) {
    e.preventDefault();
    if (
      await mutation.run("/api/ownership/reassign", {
        method: "POST",
        body: { entity_id: entity, owner_id: owner, reason },
      })
    ) {
      setRevision((r) => r + 1);
      onUpdated();
    }
  }
  async function updateEmployee(e) {
    e.preventDefault();
    if (
      await mutation.run(`/api/employees/${encodeURIComponent(employee)}`, {
        method: "PATCH",
        body: { active },
      })
    ) {
      setRevision((r) => r + 1);
      onUpdated();
    }
  }
  return (
    <>
      <div className="panel">
        <div className="panel-header padded-heading">
          <span className="panel-icon">
            <Users size={19} />
          </span>
          <div>
            <h2>Responsibilities needing an owner</h2>
            <p>
              Across all accessible projects. Missing ownership is not inferred
              from an author.
            </p>
          </div>
        </div>
        <Notice>{list.error}</Notice>
        {list.busy ? (
          <div className="loading-results">
            <LoaderCircle className="spin" size={20} />
            Loading responsibilities…
          </div>
        ) : !list.trace?.data.items.length ? (
          <Empty title="No ownership gaps found">
            No accessible active responsibilities are missing an active owner.
          </Empty>
        ) : (
          <>
            <div className="table-scroll">
              <table>
                <thead>
                  <tr>
                    <th>Entity</th>
                    <th>Type</th>
                    <th>Reason</th>
                    <th>Current owner</th>
                  </tr>
                </thead>
                <tbody>
                  {list.trace.data.items.map((row) => (
                    <tr key={row.entity_id}>
                      <td>
                        <button
                          className="text-button"
                          onClick={() => setEntity(row.entity_id)}
                        >
                          {row.entity_id}
                        </button>
                      </td>
                      <td>{row.kind}</td>
                      <td>{row.reason.replaceAll("_", " ")}</td>
                      <td>{row.owner_id || "Not recorded"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <Pagination
              total={list.trace.data.total}
              offset={offset}
              limit={10}
              onChange={setOffset}
            />
          </>
        )}
      </div>
      <div className="import-layout ownership-forms">
        <form className="panel padded-panel" onSubmit={reassign}>
          <h2>Reassign a responsibility</h2>
          <p className="muted">This creates an ownership audit event.</p>
          <label className="field">
            <span>Decision or task ID</span>
            <input
              required
              value={entity}
              onChange={(e) => setEntity(e.target.value)}
            />
          </label>
          <label className="field">
            <span>New employee ID</span>
            <input
              required
              value={owner}
              onChange={(e) => setOwner(e.target.value)}
            />
          </label>
          <label className="field">
            <span>Reason</span>
            <input
              required
              minLength={5}
              maxLength={500}
              value={reason}
              onChange={(e) => setReason(e.target.value)}
            />
          </label>
          <BusyButton busy={mutation.busy} type="submit">
            Reassign owner
          </BusyButton>
        </form>
        <form className="panel padded-panel" onSubmit={updateEmployee}>
          <h2>Test an employee departure</h2>
          <p className="muted">
            Mark the fictional owner inactive, then inspect the report. You can
            restore them to active afterward.
          </p>
          <label className="field">
            <span>Employee ID</span>
            <input
              required
              value={employee}
              onChange={(e) => setEmployee(e.target.value)}
            />
          </label>
          <label className="checkbox-field">
            <input
              type="checkbox"
              checked={active}
              onChange={(e) => setActive(e.target.checked)}
            />
            Employee is active
          </label>
          <BusyButton busy={mutation.busy} type="submit">
            Update employee
          </BusyButton>
        </form>
      </div>
      <Notice>{mutation.error}</Notice>
      {mutation.trace && (
        <Notice tone="info">
          <span className="inline-icon">
            <CheckCircle2 size={16} />
            Change saved. The report has been refreshed.
          </span>
        </Notice>
      )}
      <JsonInspector
        trace={mutation.trace}
        filename="lore-ownership-update.json"
      />
    </>
  );
}
