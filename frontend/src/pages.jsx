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
import GraphExplorer from "./GraphExplorer";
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

export function AskPage({
  call,
  projects,
  project,
  setProject,
  onExplore,
  onData,
  workbookOnly = false,
}) {
  const [question, setQuestion] = useState(
    SCENARIOS[workbookOnly ? 2 : 0].question,
  );
  const [asOf, setAsOf] = useState("");
  const [filters, setFilters] = useState(false);
  const [tab, setTab] = useState("answer");
  const result = useRequest(call);
  const data = result.trace?.data;
  useEffect(() => {
    result.reset();
  }, [project]);
  function choose(scenario) {
    setQuestion(scenario.question);
    setProject(scenario.project);
    setAsOf(scenario.asOf);
    setFilters(Boolean(scenario.asOf));
    result.reset();
  }
  function edit(update) {
    update();
    result.reset();
  }
  async function submit(e) {
    e.preventDefault();
    setTab("answer");
    await result.run("/api/knowledge/query", {
      method: "POST",
      body: {
        question,
        project_id: project || null,
        as_of: asOfTimestamp(asOf),
        ...(workbookOnly && { workbook_only: true }),
      },
    });
  }
  return (
    <div className="focused-ask">
      <div className="source-context">
        <FileText size={18} />
        <span>
          {workbookOnly
            ? "PS01_Missing_Context.xlsx · Synthetic participant data."
            : "Searching imported records."}{" "}
          <button className="text-button" onClick={onData}>
            Where does this data come from?
          </button>
        </span>
      </div>
      <section className="panel query-panel">
        <form onSubmit={submit}>
          <ProjectField
            projects={projects}
            value={project}
            onChange={(value) => edit(() => setProject(value))}
          />
          <label
            className="question-label"
            htmlFor={workbookOnly ? "workbook-question" : "question"}
          >
            Your question
          </label>
          <textarea
            id={workbookOnly ? "workbook-question" : "question"}
            className="question-input"
            rows={3}
            value={question}
            onChange={(e) => edit(() => setQuestion(e.target.value))}
            required
            minLength={2}
            maxLength={4000}
          />
          <div className="form-footer">
            <button
              className="text-button"
              type="button"
              aria-expanded={filters}
              onClick={() => setFilters(!filters)}
            >
              {asOf ? "Historical date selected" : "Choose a past date"}
            </button>
            <BusyButton type="submit" busy={result.busy}>
              <Search size={17} />
              {result.busy ? "Finding an answer…" : "Ask Lore"}
            </BusyButton>
          </div>
          {filters && (
            <div className="past-date">
              <DateField
                value={asOf}
                onChange={(value) => edit(() => setAsOf(value))}
              />
            </div>
          )}
        </form>
      </section>
      {!workbookOnly && (
        <details className="example-questions">
          <summary>Try an example question</summary>
          <div className="example-grid">
            {SCENARIOS.map((s) => (
              <button key={s.title} onClick={() => choose(s)}>
                <strong>{s.title}</strong>
                <span>{s.description}</span>
              </button>
            ))}
          </div>
          <p>Select an example, then click Ask Lore.</p>
        </details>
      )}
      <Notice>{result.error}</Notice>
      {result.busy && (
        <div className="loading-results" role="status">
          <LoaderCircle size={20} className="spin" />
          Reading accessible records and checking the decision history…
        </div>
      )}
      {!data && !result.busy && (
        <div className="quiet-help">
          <h2>Start with the example above.</h2>
          <p>
            Click <strong>Ask Lore</strong>. Then open <strong>Evidence</strong>{" "}
            to read the records behind the answer.
          </p>
        </div>
      )}
      {data && (
        <section className="results" aria-live="polite">
          <div className="result-heading">
            <h2>Your answer</h2>
            <Status value={data.resolution_status} />
          </div>
          <div className="workspace-tabs" aria-label="Answer views">
            {[
              ["answer", "Answer"],
              ["evidence", `Evidence (${data.evidence.length})`],
              ["history", "History"],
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
          {tab === "answer" && (
            <>
              <div className="answer-box">
                <p className="answer-text">{data.answer}</p>
                {data.uncertainty.length > 0 && (
                  <div className="uncertainty">
                    <strong>What is still unknown</strong>
                    <ul>
                      {data.uncertainty.map((u, i) => (
                        <li key={i}>{u}</li>
                      ))}
                    </ul>
                  </div>
                )}
              </div>
              {data.relevant_decisions.length > 0 && (
                <details className="answer-more">
                  <summary>Decision details</summary>
                  <div className="decision-grid">
                    {data.relevant_decisions.map((d) => (
                      <DecisionCard key={d.decision_id} decision={d} />
                    ))}
                  </div>
                </details>
              )}
              {data.tasks?.length > 0 && (
                <details className="answer-more">
                  <summary>
                    Related responsibilities ({data.tasks.length})
                  </summary>
                  {data.tasks.map((t) => (
                    <p key={t.task_id}>
                      <strong>{t.title}</strong> · {t.status} · Owner:{" "}
                      {t.owner_id || "Not recorded"}
                    </p>
                  ))}
                </details>
              )}
              <div className="answer-next">
                <span>
                  {data.evidence.length
                    ? "Next: check the original records."
                    : "Try another question or a project your account can access."}
                </span>
                {data.evidence.length > 0 && (
                  <button className="button" onClick={() => setTab("evidence")}>
                    Read the evidence
                  </button>
                )}
              </div>
            </>
          )}
          {tab === "evidence" && (
            <>
              <p className="section-intro">
                Open a source to read the original text. These are the records
                returned for this question.
              </p>
              {data.evidence.length ? (
                <EvidenceList evidence={data.evidence} />
              ) : (
                <Empty title="No accessible evidence">
                  This request returned no source records for your account.
                </Empty>
              )}
              <div className="answer-next">
                <span>Want to see how this project’s records connect?</span>
                <button className="button" onClick={onExplore}>
                  View current project graph
                </button>
              </div>
            </>
          )}
          {tab === "history" && (
            <>
              {data.decision_history.length ? (
                <div className="panel timeline-panel">
                  <Timeline decisions={data.decision_history} />
                </div>
              ) : (
                <Empty title="No history returned">
                  There is no accessible decision history for this answer.
                </Empty>
              )}
              {data.authorized_conflicts.length > 0 && (
                <details className="answer-more">
                  <summary>
                    Conflicts and superseded records (
                    {data.authorized_conflicts.length})
                  </summary>
                  {data.authorized_conflicts.map((c, i) => (
                    <p key={i}>{c.explanation}</p>
                  ))}
                </details>
              )}
            </>
          )}
          <JsonInspector trace={result.trace} filename="lore-answer.json" />
        </section>
      )}
    </div>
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

export function GraphPage({
  call,
  project,
  setProject,
  projects,
  focusId,
  startInProject,
  workbookOnly = false,
}) {
  const showSources = !startInProject;
  const [focus, setFocus] = useState(focusId || "");
  const result = useRequest(call);
  const data = result.trace?.data;
  const graphFilters = { limit: 80, workbook_only: workbookOnly || undefined };
  const projectGraphPath = project
    ? `/api/projects/${encodeURIComponent(project)}/graph`
    : "/api/graph";
  async function load(e) {
    e?.preventDefault();
    await result.run(
      showSources
        ? `/api/graph/sources${queryString({ focus_id: focus, limit: 80 })}`
        : projectGraphPath + queryString(graphFilters),
    );
  }
  useEffect(() => {
    load();
  }, [project, call, showSources, focus, workbookOnly]);
  return (
    <>
      {showSources ? (
        <div className="graph-explanation">
          <p>
            Browse imported GitHub records and Slack messages by repository or
            channel. Direct references connect individual records.
          </p>
          {focus && (
            <button className="button" onClick={() => setFocus("")}>
              Show all imported sources
            </button>
          )}
        </div>
      ) : (
        <form className="panel filter-panel graph-filter" onSubmit={load}>
          <ProjectField
            projects={projects}
            value={project}
            onChange={setProject}
          />
          <BusyButton busy={result.busy} type="submit">
            <GitBranch size={17} />
            {result.busy ? "Loading graph…" : "Load graph"}
          </BusyButton>
        </form>
      )}
      <Notice>{result.error}</Notice>
      {data?.truncated && (
        <Notice tone="info">
          {showSources
            ? "Showing a limited set of records. Open the graph from an activity record to focus on its connections."
            : "This is part of a larger graph. Choose Explore neighbors to load more nearby records."}
        </Notice>
      )}
      {data?.nodes.length ? (
        <>
          <div className="graph-meta">
            <span>
              {data.nodes.length} loaded nodes · {data.edges.length}{" "}
              relationships
            </span>
            <span>Imported evidence · access filtered</span>
          </div>
          <GraphExplorer
            key={result.trace.path + result.trace.elapsed}
            data={data}
            initialNodeId={focus}
            onExplore={
              showSources
                ? undefined
                : (id) =>
                    result.run(
                      `/api/graph/entity/${encodeURIComponent(id)}${queryString(
                        {
                          ...graphFilters,
                          depth: 2,
                          project_id: workbookOnly ? project : undefined,
                        },
                      )}`,
                    )
            }
          />
          <JsonInspector trace={result.trace} filename="lore-graph.json" />
        </>
      ) : (
        data &&
        !result.busy && (
          <Empty
            title={
              showSources
                ? "No imported records available to this account"
                : "No accessible graph nodes"
            }
          >
            {showSources
              ? "Import records in Manage data, or switch to the account that imported them."
              : "Choose another project or account to explore its imported records."}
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

export function AdminPage({ call, onUpdated, onAsk, readOnly, mode = "import" }) {
  const tab = mode;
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
      {tab === "ownership" ? (
        <OwnershipPage call={call} onUpdated={onUpdated} readOnly={readOnly} />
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
            <details className="panel padded-panel advanced-import">
              <summary>Add records as JSON · advanced</summary>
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
            </details>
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
              <p>
                {result.trace.data.counts.inserted > 0
                  ? `${result.trace.data.counts.inserted} new records added. Accounts with access can now query them.`
                  : "No new records were added."}{" "}
                {result.trace.data.counts.duplicates > 0
                  ? `${result.trace.data.counts.duplicates} records already existed and were left unchanged.`
                  : ""}
              </p>
              <button className="button button-primary" onClick={onAsk}>
                Ask about imported records
              </button>
              {result.trace.data.issues.length > 0 && (
                <Notice tone="info">
                  <strong>Rows needing attention</strong>
                  <ul>
                    {result.trace.data.issues.map((issue, i) => (
                      <li key={i}>
                        Row {issue.row ?? "unknown"}:{" "}
                        {issue.error || "Check the source record."}
                      </li>
                    ))}
                  </ul>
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

function OwnershipPage({ call, onUpdated, readOnly }) {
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
      {!readOnly && (
        <>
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
              <div className="ownership-actions">
                <BusyButton busy={mutation.busy} type="submit">
                  Reassign owner
                </BusyButton>
              </div>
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
              <div className="ownership-actions">
                <BusyButton busy={mutation.busy} type="submit">
                  Update employee
                </BusyButton>
              </div>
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
      )}
    </>
  );
}
