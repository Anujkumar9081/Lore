import { useEffect, useRef, useState } from "react";
import { dateLabel } from "./api";
import {
  BusyButton,
  Empty,
  EvidenceList,
  JsonInspector,
  Notice,
} from "./components";

import SourceAccess from "./SourceAccess";

const defaultQuestion = "What’s happening in this source?";
const keyFor = ({ provider, source }) => JSON.stringify([provider, source]);

export default function ImportedQuestion({
  call,
  active,
  revision,
  onData,
  onWorkbook,
  onGraph,
  onAgent,
  canShare,
  agentMode = false,
  initialChoice = "",
}) {
  const [catalog, setCatalog] = useState(null);
  const [choice, setChoice] = useState(initialChoice);
  const [question, setQuestion] = useState(defaultQuestion);
  const [trace, setTrace] = useState(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const running = useRef(null);
  const evidence = useRef(new Map());
  const sources = catalog || [];
  const selected =
    sources.find((item) => keyFor(item) === choice) || sources[0];
  useEffect(() => {
    if (!active) return;
    const controller = new AbortController();
    call("/api/activity", { signal: controller.signal })
      .then(({ data }) => {
        if (!controller.signal.aborted) setCatalog(data.sources);
      })
      .catch((e) => {
        if (!controller.signal.aborted) setError(e.message);
      });
    return () => controller.abort();
  }, [call, active, revision]);
  useEffect(() => () => running.current?.abort(), []);

  function reset() {
    running.current?.abort();
    setTrace(null);
    setBusy(false);
    setError("");
  }

  async function submit(event) {
    event.preventDefault();
    if (!selected) return;
    reset();
    const controller = new AbortController();
    running.current = controller;
    const path = `/api/activity/${selected.provider}`;
    const task = question.trim().replace(/[‘’]/g, "'");
    setBusy(true);
    try {
      const response = await call(path + (agentMode ? "/context" : "/answer"), {
        method: "POST",
        signal: controller.signal,
        body: { task, source: selected.source },
      });
      if (!controller.signal.aborted)
        setTrace({
          ...response,
          source: selected.source,
          provider: selected.provider,
        });
    } catch (e) {
      if (!controller.signal.aborted) setError(e.message);
    } finally {
      if (running.current === controller) setBusy(false);
    }
  }

  function openCitation(number) {
    const details = evidence.current.get(number)?.querySelector("details");
    if (!details) return;
    details.open = true;
    details.querySelector("summary")?.focus();
  }

  return (
    <div className="focused-ask data-overview">
      <Notice>{error}</Notice>
      {!catalog && !error && (
        <p role="status">Checking your imported sources…</p>
      )}
      {catalog && !selected && (
        <Empty title="No imported sources available">
          Import a GitHub repo or Slack channel in Manage data, or switch to the
          account that imported it.
        </Empty>
      )}
      {selected && (
        <section className="panel query-panel">
          <form onSubmit={submit}>
            <label className="field">
              <span>{agentMode ? "Agent context from" : "Ask about"}</span>
              <select
                value={
                  choice && sources.some((item) => keyFor(item) === choice)
                    ? choice
                    : ""
                }
                onChange={(e) => {
                  reset();
                  setChoice(e.target.value);
                }}
              >
                <option value="">
                  Most recent import · {sources[0].provider} ·{" "}
                  {sources[0].source}
                </option>
                {sources.map((item) => (
                  <option key={keyFor(item)} value={keyFor(item)}>
                    {item.provider} · {item.source}
                  </option>
                ))}
              </select>
            </label>
            <p className="small muted">
              {selected.count} stored records · Last imported{" "}
              {dateLabel(selected.latest_import_at)} IST.
            </p>
            <label className="question-label" htmlFor="import-question">
              {agentMode
                ? "What does the agent need to know?"
                : "Your question"}
            </label>
            <textarea
              id="import-question"
              className="question-input"
              rows={3}
              value={question}
              onChange={(e) => {
                reset();
                setQuestion(e.target.value);
              }}
              required
              minLength={2}
              maxLength={4000}
            />
            <div className="form-footer">
              <span className="muted">
                {agentMode
                  ? "Searches the records already imported."
                  : "Uses imported records and their verified connections."}
              </span>
              <BusyButton busy={busy} type="submit">
                {busy
                  ? "Reading imported records…"
                  : agentMode
                    ? "Get agent context"
                    : "Ask Lore"}
              </BusyButton>
            </div>
          </form>
        </section>
      )}
      {trace && (
        <section className="panel padded-panel" aria-live="polite">
          <h2>
            {agentMode ? "Agent context" : "Answer"} from {trace.source}
          </h2>
          {!agentMode && (
            <>
              {trace.data.paragraphs.map(({ text, citations }, index) => (
                <p className="answer-text" key={index}>
                  {text}{" "}
                  {citations.map((number) => (
                    <button
                      key={number}
                      type="button"
                      className="text-button"
                      aria-label={`Open source ${number}`}
                      onClick={() => openCitation(number)}
                    >
                      [{number}]
                    </button>
                  ))}
                </p>
              ))}
              {trace.data.relationships.length > 0 && (
                <>
                  <h3>Knowledge graph connections</h3>
                  <ul>
                    {trace.data.relationships.map((link) => (
                      <li key={link.id}>
                        Source {link.citations[0]} links to GitHub source{" "}
                        {link.citations[1]}.{" "}
                        {onGraph && (
                          <button
                            type="button"
                            className="text-button"
                            onClick={() => onGraph(link.source)}
                          >
                            View connection
                          </button>
                        )}
                      </li>
                    ))}
                  </ul>
                </>
              )}
              {trace.data.records.length > 0 && <h3>Sources</h3>}
            </>
          )}
          {trace.data.records.length ? (
            trace.data.records.map((record) => (
              <div
                className="activity-record"
                key={record.source_id}
                ref={(element) => {
                  if (element && record.citation)
                    evidence.current.set(record.citation, element);
                  else evidence.current.delete(record.citation);
                }}
              >
                {!agentMode && (
                  <p className="small muted">
                    [{record.citation}] {record.provider} · {record.source}
                  </p>
                )}
                <EvidenceList evidence={[record]} />
                {onGraph && (
                  <button
                    className="text-button"
                    onClick={() => onGraph(record.source_id)}
                  >
                    See this record in the knowledge graph
                  </button>
                )}
              </div>
            ))
          ) : agentMode ? (
            <p>
              No matching records in this import. Try different keywords, or ask
              “What’s happening in this source?”
            </p>
          ) : null}
          <JsonInspector
            trace={trace}
            filename={`lore-${trace.provider.toLowerCase()}-evidence.json`}
          />
        </section>
      )}
      {canShare && selected && (
        <SourceAccess key={keyFor(selected)} call={call} selection={selected} />
      )}
      <div>
        {onAgent && selected && (
          <>
            <button
              className="text-button"
              onClick={() => onAgent(keyFor(selected))}
            >
              Get agent context for this source
            </button>{" "}
            <span className="muted">·</span>{" "}
          </>
        )}
        <button className="text-button" onClick={onData}>
          Manage imports
        </button>{" "}
        <span className="muted">·</span>{" "}
        <button className="text-button" onClick={onWorkbook}>
          {agentMode ? "Decision context" : "Workbook questions"}
        </button>
      </div>
    </div>
  );
}
