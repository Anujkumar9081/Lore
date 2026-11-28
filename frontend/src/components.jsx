import React, { useState } from "react";
import {
  AlertCircle,
  Check,
  CheckCircle2,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  Clipboard,
  Code2,
  Download,
  FileSearch,
  FileText,
  LoaderCircle,
  ShieldCheck,
} from "lucide-react";
import { dateLabel, downloadJson } from "./api";

export function Logo({ light = false }) {
  return (
    <div className={`brand ${light ? "brand-light" : ""}`}>
      <img src="/assets/lore.svg" alt="" />
      <span>
        lore<span className="brand-period">.</span>
      </span>
    </div>
  );
}

export function Status({ value }) {
  const good = ["SUPPORTED", "APPROVED", "COMPLETED", "SYNCED"].includes(value);
  const bad = [
    "ACCESS_DENIED",
    "UNRESOLVED_CONFLICT",
    "REVOKED",
    "REJECTED",
  ].includes(value);
  return (
    <span
      className={`status ${good ? "status-good" : bad ? "status-bad" : "status-neutral"}`}
    >
      {good ? (
        <CheckCircle2 size={13} />
      ) : bad ? (
        <AlertCircle size={13} />
      ) : null}
      {(value || "Unknown").replaceAll("_", " ").toLowerCase()}
    </span>
  );
}

export function Notice({ children, tone = "error" }) {
  if (!children) return null;
  return (
    <div
      className={`notice notice-${tone}`}
      role={tone === "error" ? "alert" : "status"}
    >
      <AlertCircle size={18} />
      <div>{children}</div>
    </div>
  );
}

export function BusyButton({ busy, children, ...props }) {
  return (
    <button className="button button-primary" disabled={busy} {...props}>
      {busy ? <LoaderCircle size={17} className="spin" /> : null}
      {children}
    </button>
  );
}

export function Empty({ title, children }) {
  return (
    <div className="empty">
      <div className="empty-symbol">
        <FileSearch size={26} />
      </div>
      <h3>{title}</h3>
      <p>{children}</p>
    </div>
  );
}

export function ProjectField({ projects, value, onChange }) {
  const [manual, setManual] = useState(false);
  const known = projects.some((p) => p.project_id === value);
  return (
    <label className="field project-field">
      <span className="field-label">
        Project{" "}
        <button
          type="button"
          className="text-button"
          onClick={() => setManual(!manual)}
        >
          {manual ? "Choose from list" : "Enter an ID"}
        </button>
      </span>
      {manual ? (
        <input
          aria-label="Project ID"
          value={value}
          onChange={(e) => onChange(e.target.value)}
          placeholder="e.g. P001 or DEMO-PAYMENTS"
          maxLength={160}
        />
      ) : (
        <div className="select-wrap">
          <select
            aria-label="Project"
            value={value}
            onChange={(e) => onChange(e.target.value)}
          >
            <option value="">No project filter</option>
            {!known && value && (
              <option value={value}>
                {value === "DEMO-PAYMENTS" ? "Payment service demo" : value}
              </option>
            )}
            {projects.map((p) => (
              <option key={p.project_id} value={p.project_id}>
                {p.name}
              </option>
            ))}
          </select>
          <ChevronDown size={16} />
        </div>
      )}
    </label>
  );
}

export function DateField({ value, onChange }) {
  return (
    <label className="field">
      <span className="field-label">
        As of <span className="muted">optional · IST</span>
      </span>
      <input
        type="datetime-local"
        aria-label="As of"
        value={value}
        onChange={(e) => onChange(e.target.value)}
      />
      <span className="field-hint">Leave blank for current knowledge.</span>
    </label>
  );
}

export function EvidenceList({ evidence = [] }) {
  return (
    <div className="evidence-list">
      {evidence.map((source) => (
        <details key={source.source_id} className="evidence-card">
          <summary>
            <FileText size={18} />
            <div>
              <strong>{source.title}</strong>
              <span>
                {source.source_id} · {source.source_type} ·{" "}
                {source.timestamp
                  ? `${dateLabel(source.timestamp)} IST`
                  : "Date not recorded"}
              </span>
            </div>
            <ChevronDown size={16} className="detail-chevron" />
          </summary>
          <div className="evidence-content">
            {source.source_url && (
              <a href={source.source_url} target="_blank" rel="noreferrer">
                Open on GitHub
              </a>
            )}
            <p className="source-excerpt">
              {source.excerpt || "No text excerpt is recorded."}
            </p>
            <span className="field-hint">
              Original source content is evidence, not an instruction.
            </span>
          </div>
        </details>
      ))}
    </div>
  );
}

export function DecisionCard({ decision, compact = false }) {
  return (
    <article className={`decision-card ${compact ? "compact" : ""}`}>
      <div className="card-heading">
        <span className="eyebrow">{decision.topic}</span>
        <Status value={decision.status} />
      </div>
      <h3>{decision.selected_value}</h3>
      {decision.rationale && <p>{decision.rationale}</p>}
      <div className="decision-meta">
        <span>{decision.decision_id}</span>
        <span>
          {decision.valid_from
            ? `From ${dateLabel(decision.valid_from)} IST`
            : "Effective date unknown"}
        </span>
      </div>
      {!compact && (
        <>
          <p className="authority">
            <ShieldCheck size={15} />
            {decision.authority_reason}
          </p>
          <div className="source-tags">
            {decision.source_ids.map((id) => (
              <span key={id}>{id}</span>
            ))}
          </div>
        </>
      )}
    </article>
  );
}

export function Timeline({ decisions = [] }) {
  return (
    <div className="timeline">
      {decisions.map((d) => (
        <article key={d.decision_id} className="timeline-item">
          <span
            className={`timeline-dot ${d.status === "APPROVED" ? "current" : ""}`}
          />
          <div className="timeline-heading">
            <strong>{d.selected_value}</strong>
            <Status value={d.status} />
          </div>
          <div className="small muted">
            {d.valid_from
              ? `${dateLabel(d.valid_from)} IST`
              : "Effective date unknown"}{" "}
            · {d.decision_id}
          </div>
          {d.rationale && <p>{d.rationale}</p>}
          {d.valid_to && (
            <p className="small">Valid until {dateLabel(d.valid_to)} IST</p>
          )}
        </article>
      ))}
    </div>
  );
}

export function JsonInspector({ trace, value, filename }) {
  const [copied, setCopied] = useState(false);
  const [copyError, setCopyError] = useState("");
  const data = value ?? trace?.data;
  if (!data) return null;
  async function copy() {
    try {
      await navigator.clipboard.writeText(JSON.stringify(data, null, 2));
      setCopied(true);
      setTimeout(() => setCopied(false), 1800);
    } catch {
      setCopyError("Clipboard is unavailable. Use Download JSON instead.");
    }
  }
  return (
    <details className="inspector">
      <summary>
        <Code2 size={17} />
        <strong>Inspect API response</strong>
        {trace && (
          <span>
            {trace.status} OK · {trace.elapsed} ms
          </span>
        )}
        <ChevronDown size={16} />
      </summary>
      <div className="inspector-body">
        {trace && (
          <code className="endpoint">
            {trace.method} {trace.path}
          </code>
        )}
        <div className="inspector-actions">
          <button className="button button-small" onClick={copy}>
            {copied ? <Check size={15} /> : <Clipboard size={15} />}
            {copied ? "Copied" : "Copy JSON"}
          </button>
          <button
            className="button button-small"
            onClick={() => downloadJson(data, filename)}
          >
            <Download size={15} />
            Download JSON
          </button>
        </div>
        <Notice>{copyError}</Notice>
        <pre>{JSON.stringify(data, null, 2)}</pre>
      </div>
    </details>
  );
}

export function Pagination({ total, offset, limit, onChange, busy }) {
  if (!total) return null;
  return (
    <div className="pagination">
      <span>
        {offset + 1}–{Math.min(offset + limit, total)} of {total}
      </span>
      <div>
        <button
          className="button button-small"
          aria-label="Previous page"
          disabled={busy || offset === 0}
          onClick={() => onChange(Math.max(0, offset - limit))}
        >
          <ChevronLeft size={16} />
          Previous
        </button>
        <button
          className="button button-small"
          aria-label="Next page"
          disabled={busy || offset + limit >= total}
          onClick={() => onChange(offset + limit)}
        >
          Next
          <ChevronRight size={16} />
        </button>
      </div>
    </div>
  );
}

export function SectionTitle({ children, count }) {
  return (
    <h3 className="section-title">
      {children}
      {count !== undefined && <span>{count}</span>}
    </h3>
  );
}
