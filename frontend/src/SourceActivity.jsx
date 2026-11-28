import { useEffect, useState } from "react";
import { queryString, dateLabel } from "./api";
import SourceAccess from "./SourceAccess";
import {
  BusyButton,
  Empty,
  EvidenceList,
  JsonInspector,
  Notice,
} from "./components";

export default function SourceActivity({ provider, call, onGraph, onConnect }) {
  const [source, setSource] = useState("");
  const [data, setData] = useState(null);
  const [packet, setPacket] = useState(null);
  const [task, setTask] = useState("");
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const path = `/api/activity/${provider}`;
  const sourceLabel = provider === "Slack" ? "Channel" : "Repository";

  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    setError("");
    call(path + queryString({ source }), { signal: controller.signal })
      .then(({ data }) => {
        if (!controller.signal.aborted) setData(data);
      })
      .catch((e) => {
        if (!controller.signal.aborted) setError(e.message);
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });
    return () => controller.abort();
  }, [call, path, source]);

  async function getContext(event) {
    event.preventDefault();
    setBusy(true);
    setPacket(null);
    setError("");
    try {
      const result = await call(path + "/context", {
        method: "POST",
        body: { task: task.trim(), source: source || null },
      });
      setPacket(result);
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }
  const shown = packet?.data.records ?? data?.records ?? [];
  return (
    <div className="focused-ask data-overview">
      {onConnect && (
        <div>
          <button className="button" onClick={onConnect}>
            Import from {provider}
          </button>
        </div>
      )}
      <Notice>{error}</Notice>
      {loading ? (
        <p role="status">Loading {provider} records…</p>
      ) : !data?.sources.length ? (
        <Empty title={`No ${provider} activity available`}>
          {onConnect
            ? `Import a ${sourceLabel.toLowerCase()} to see its recent records here.`
            : `A Lore Admin can share an imported ${sourceLabel.toLowerCase()} with your account.`}
        </Empty>
      ) : (
        <>
          <section className="panel padded-panel">
            <form onSubmit={getContext}>
              <label className="field">
                <span>{sourceLabel}</span>
                <select
                  value={source}
                  disabled={busy}
                  onChange={(e) => {
                    setPacket(null);
                    setSource(e.target.value);
                  }}
                >
                  <option value="">
                    {provider === "Slack" ? "All channels" : "All repositories"}
                  </option>
                  {data.sources.map((name) => (
                    <option key={name}>{name}</option>
                  ))}
                </select>
              </label>
              <label className="field">
                <span>What does your agent need to know?</span>
                <textarea
                  className="question-input"
                  value={task}
                  onChange={(e) => {
                    setTask(e.target.value);
                    setPacket(null);
                  }}
                  rows={2}
                  placeholder={
                    provider === "Slack"
                      ? "Find updates about the payments rollout"
                      : "Find discussions about payment retries"
                  }
                  minLength={2}
                  maxLength={4000}
                  required
                  disabled={busy}
                />
              </label>
              <div className="form-footer">
                <BusyButton type="submit" busy={busy}>
                  Get agent context
                </BusyButton>
                {packet && (
                  <button
                    type="button"
                    className="button"
                    onClick={() => setPacket(null)}
                  >
                    Back to recent activity
                  </button>
                )}
              </div>
            </form>
          </section>
          {onConnect &&
            (source ? (
              <SourceAccess
                key={source}
                call={call}
                selection={{ provider, source }}
                staff
              />
            ) : (
              <p className="small muted">
                Choose a {sourceLabel.toLowerCase()} above to share its records
                with staff.
              </p>
            ))}
          <section className="panel padded-panel">
            <h2>
              {packet
                ? "Relevant records for your agent"
                : "Recent imported activity"}
            </h2>
            <p className="muted">
              {packet
                ? "Open a record to read the evidence, or download the context as JSON."
                : data.latest_import_at
                  ? `Last imported ${dateLabel(data.latest_import_at)} IST.`
                  : "Choose a source to see its activity."}
            </p>
            {shown.length ? (
              shown.map((record) => (
                <div className="activity-record" key={record.source_id}>
                  <p className="small muted">{record.source}</p>
                  <EvidenceList evidence={[record]} />
                  <button
                    className="text-button"
                    onClick={() => onGraph(record.source_id)}
                  >
                    Check related records in the graph
                  </button>
                </div>
              ))
            ) : (
              <p>
                {packet
                  ? "No matching records in this source. Try another phrase."
                  : "There are no imported records for this source."}
              </p>
            )}
            {packet && (
              <JsonInspector
                trace={packet}
                filename={`lore-${provider.toLowerCase()}-context.json`}
              />
            )}
          </section>
        </>
      )}
    </div>
  );
}
