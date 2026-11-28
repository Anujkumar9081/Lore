import { useEffect, useMemo, useRef, useState } from "react";
import {
  GitBranch,
  Minus,
  Plus,
  RotateCcw,
  Pause,
  Play,
  Search,
} from "lucide-react";

const COLORS = {
  Project: "#e9e5dc",
  Repository: "#a5b6ff",
  Channel: "#c7afea",
  Decision: "#9cccb1",
  Proposal: "#e5c18d",
  DecisionTopic: "#a5b6ff",
  Employee: "#c7afea",
  Document: "#96c8dc",
  Message: "#96c8dc",
  Meeting: "#96c8dc",
  Task: "#96c8dc",
  Reason: "#e5c18d",
  Constraint: "#e5c18d",
};
const RELATIONS = {
  RELATED_TO: "relates to",
  LINKS_TO: "links directly to",
  IMPORTED_FROM: "was imported from",
  AUTHORED_BY: "was written by",
  SUPPORTED_BY: "is supported by",
  ASSIGNED_TO: "is assigned to",
  OWNED_BY: "is owned by",
  APPROVED_BY: "was approved by",
  SUPERSEDES: "replaces",
  REVOKES: "revokes",
  MENTIONED_IN: "is mentioned in",
  JUSTIFIED_BY: "is explained by",
  CONSTRAINED_BY: "must respect",
};
const TYPES = {
  Repository: "An imported GitHub repository.",
  Channel: "An imported Slack channel.",
  Decision:
    "A decision extracted from source records. Its current approval status is shown in Decisions.",
  Proposal: "A suggestion that has not established an approved decision.",
  Document: "An imported document record, not a live Google Docs connection.",
  Message: "An imported message record, not a live Slack connection.",
  Meeting: "An imported meeting record, not a live meeting recording.",
  Employee: "A person referenced by an accessible record.",
  Reason: "The recorded explanation behind a decision.",
  Constraint: "A requirement that the decision must preserve.",
  Project: "The project these records belong to.",
  DecisionTopic: "The question or topic these decisions address.",
  Task: "An imported responsibility or follow-up task.",
};
const defaultId = (data) =>
  (
    data.nodes.find((n) =>
      ["Decision", "Repository", "Channel"].includes(n.label),
    ) || data.nodes[0]
  )?.id;

export default function GraphExplorer({ data, onExplore, initialNodeId }) {
  const [selectedId, setSelectedId] = useState(() =>
    data.nodes.some((node) => node.id === initialNodeId)
      ? initialNodeId
      : defaultId(data),
  );
  const [focus, setFocus] = useState(true);
  const [search, setSearch] = useState("");
  const [motion, setMotion] = useState(
    () => !window.matchMedia("(prefers-reduced-motion: reduce)").matches,
  );
  const [camera, setCamera] = useState({ x: 0, y: 0, scale: 1 });
  const [moved, setMoved] = useState({});
  const svg = useRef(null);
  const drag = useRef(null);
  const selected = data.nodes.find((n) => n.id === selectedId);
  const related = data.edges.filter(
    (e) => e.source === selectedId || e.target === selectedId,
  );
  const neighbors = new Set([
    selectedId,
    ...related.flatMap((e) => [e.source, e.target]),
  ]);
  const visible = data.nodes.filter((n) => !focus || neighbors.has(n.id));
  const positions = useMemo(() => {
    const nodes = data.nodes.filter(
      (n) =>
        n.id !== selectedId &&
        (!focus ||
          data.edges.some(
            (e) =>
              (e.source === selectedId && e.target === n.id) ||
              (e.target === selectedId && e.source === n.id),
          )),
    );
    const points = { [selectedId]: { x: 500, y: 330 } };
    nodes.forEach((n, i) => {
      const ring = Math.floor(i / 8),
        count = Math.min(8, nodes.length - ring * 8);
      const angle = ((i % 8) / count) * Math.PI * 2 - Math.PI / 2;
      points[n.id] = {
        x: 500 + Math.cos(angle) * (330 + ring * 260),
        y: 330 + Math.sin(angle) * (245 + ring * 210),
      };
    });
    return points;
  }, [data, selectedId, focus]);
  function fit() {
    const points = Object.values(positions);
    const left = Math.min(...points.map((p) => p.x)) - 105,
      right = Math.max(...points.map((p) => p.x)) + 105;
    const top = Math.min(...points.map((p) => p.y)) - 45,
      bottom = Math.max(...points.map((p) => p.y)) + 45;
    const scale = Math.min(1.3, 960 / (right - left), 610 / (bottom - top));
    setCamera({
      scale,
      x: 500 - ((left + right) / 2) * scale,
      y: 330 - ((top + bottom) / 2) * scale,
    });
    setMoved({});
  }
  useEffect(fit, [positions]);
  function choose(id) {
    setSelectedId(id);
    setSearch("");
  }
  function zoom(factor) {
    setCamera((c) => {
      const scale = Math.max(0.12, Math.min(3, c.scale * factor));
      return {
        scale,
        x: 500 - ((500 - c.x) * scale) / c.scale,
        y: 330 - ((330 - c.y) * scale) / c.scale,
      };
    });
  }
  function point(e) {
    const p = svg.current.createSVGPoint();
    p.x = e.clientX;
    p.y = e.clientY;
    return p.matrixTransform(svg.current.getScreenCTM().inverse());
  }
  function start(e, id) {
    if (e.button !== 0) return;
    e.stopPropagation();
    svg.current.setPointerCapture(e.pointerId);
    drag.current = {
      id,
      start: point(e),
      camera,
      origin: moved[id] || positions[id],
      distance: 0,
    };
  }
  function move(e) {
    if (!drag.current) return;
    const d = drag.current,
      p = point(e),
      dx = p.x - d.start.x,
      dy = p.y - d.start.y;
    d.distance = Math.max(d.distance, Math.abs(dx) + Math.abs(dy));
    if (d.id)
      setMoved((old) => ({
        ...old,
        [d.id]: {
          x: d.origin.x + dx / d.camera.scale,
          y: d.origin.y + dy / d.camera.scale,
        },
      }));
    else setCamera({ ...d.camera, x: d.camera.x + dx, y: d.camera.y + dy });
  }
  function end() {
    const d = drag.current;
    drag.current = null;
    if (d?.id && d.distance < 5) choose(d.id);
  }
  const matches = search.trim()
    ? data.nodes
        .filter((n) =>
          `${n.name} ${n.id} ${n.label}`
            .toLowerCase()
            .includes(search.toLowerCase()),
        )
        .slice(0, 12)
    : [];
  return (
    <div className="explorer">
      <div className="graph-toolbar panel">
        <label className="graph-search">
          <Search size={18} />
          <input
            aria-label="Find a graph node"
            placeholder="Find a person, decision, or source…"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </label>
        <label className="checkbox-field">
          <input
            type="checkbox"
            checked={focus}
            onChange={(e) => setFocus(e.target.checked)}
          />
          Focus connections
        </label>
        <button className="button" onClick={() => setMotion(!motion)}>
          {motion ? <Pause size={16} /> : <Play size={16} />}{" "}
          {motion ? "Pause animation" : "Animate connections"}
        </button>
        {search && (
          <div className="graph-search-results">
            {matches.length ? (
              matches.map((n) => (
                <button key={n.id} onClick={() => choose(n.id)}>
                  {n.name}
                  <small>
                    {n.label} · {n.id}
                  </small>
                </button>
              ))
            ) : (
              <p>No matching nodes in this loaded graph.</p>
            )}
          </div>
        )}
      </div>
      <div className="explorer-layout">
        <div className="panel graph-panel interactive-graph">
          <div className="graph-controls">
            <button
              className="icon-button"
              aria-label="Zoom in"
              onClick={() => zoom(1.25)}
            >
              <Plus size={18} />
            </button>
            <span aria-label="Graph zoom">
              {Math.round(camera.scale * 100)}%
            </span>
            <button
              className="icon-button"
              aria-label="Zoom out"
              onClick={() => zoom(0.8)}
            >
              <Minus size={18} />
            </button>
            <button className="button" onClick={fit}>
              <RotateCcw size={16} />
              Fit view
            </button>
          </div>
          <svg
            ref={svg}
            viewBox="0 0 1000 660"
            aria-label="Authorized knowledge graph"
            className="interactive-canvas"
            onPointerDown={(e) => start(e)}
            onPointerMove={move}
            onPointerUp={end}
            onPointerCancel={() => {
              drag.current = null;
            }}
          >
            <defs>
              <marker
                id="relation-tip"
                viewBox="0 0 10 10"
                refX="9"
                refY="5"
                markerWidth="5"
                markerHeight="5"
                orient="auto-start-reverse"
              >
                <path d="M0 0 L10 5 L0 10Z" fill="#7e8ea7" />
              </marker>
            </defs>
            <g
              transform={`translate(${camera.x} ${camera.y}) scale(${camera.scale})`}
            >
              {data.edges.map((e) => {
                if (!positions[e.source] || !positions[e.target]) return null;
                const a = moved[e.source] || positions[e.source],
                  b = moved[e.target] || positions[e.target];
                const dx = b.x - a.x,
                  dy = b.y - a.y,
                  distance = Math.hypot(dx, dy) || 1;
                const trim = Math.min(
                  distance / 3,
                  Math.min(
                    105 / Math.max(Math.abs(dx / distance), 0.01),
                    36 / Math.max(Math.abs(dy / distance), 0.01),
                  ),
                );
                const active =
                  neighbors.has(e.source) && neighbors.has(e.target);
                return (
                  <line
                    key={e.id}
                    x1={a.x}
                    y1={a.y}
                    x2={b.x - (dx / distance) * trim}
                    y2={b.y - (dy / distance) * trim}
                    markerEnd="url(#relation-tip)"
                    className={`explorer-edge ${motion && active ? "flowing" : ""}`}
                    opacity={active ? 1 : 0.3}
                  >
                    <title>
                      {e.explanation || RELATIONS[e.relation] || e.relation}
                    </title>
                  </line>
                );
              })}
              {visible.map((n) => {
                const p = moved[n.id] || positions[n.id];
                return (
                  <g
                    key={n.id}
                    transform={`translate(${p.x} ${p.y})`}
                    className={`graph-node explorer-node ${n.id === selectedId ? "selected" : ""}`}
                    role="button"
                    tabIndex="0"
                    aria-label={`${n.label}: ${n.name}`}
                    onPointerDown={(e) => start(e, n.id)}
                    onKeyDown={(e) => {
                      if (e.key === "Enter" || e.key === " ") {
                        e.preventDefault();
                        choose(n.id);
                      }
                    }}
                  >
                    <title>
                      {n.name} · {n.id}
                    </title>
                    <rect x="-102" y="-35" width="204" height="70" rx="14" />
                    <circle
                      cx="-85"
                      cy="-15"
                      r="4"
                      fill={COLORS[n.label] || "#657982"}
                    />
                    <text x="-74" y="-10" className="explorer-type">
                      {n.label === "DecisionTopic" ? "Topic" : n.label}
                    </text>
                    <text x="-85" y="14" className="explorer-name">
                      {n.name.length > 23 ? `${n.name.slice(0, 22)}…` : n.name}
                    </text>
                  </g>
                );
              })}
            </g>
          </svg>
          <p className="graph-instructions">
            Drag the background to move. Drag a card to arrange it. Select a
            card to follow its connections.
          </p>
          <div className="graph-legend">
            {[...new Set(visible.map((n) => n.label))].map((label) => (
              <span key={label}>
                <i style={{ background: COLORS[label] }} />
                {label}
              </span>
            ))}
          </div>
        </div>
        <aside
          className="panel graph-inspector"
          aria-label="Selected node details"
        >
          {selected && (
            <>
              <span className="eyebrow">
                {selected.provider || selected.label}
              </span>
              <h2>{selected.name}</h2>
              <p>
                {["Document", "Message"].includes(selected.label) &&
                selected.provider
                  ? `A record imported from ${selected.provider}.`
                  : TYPES[selected.label] ||
                    "A connection extracted from accessible records."}
              </p>
              {selected.url && (
                <p>
                  <a href={selected.url} target="_blank" rel="noreferrer">
                    Open on GitHub
                  </a>
                </p>
              )}
              {!["Repository", "Channel"].includes(selected.label) && (
                <code>{selected.id}</code>
              )}
              <h3>Connected to this</h3>
              {related.length === 0 && (
                <p className="small muted">
                  No verified relationships for this record in this view.
                </p>
              )}
              <div className="relationship-list">
                {related.map((e) => {
                  const source = data.nodes.find((n) => n.id === e.source),
                    target = data.nodes.find((n) => n.id === e.target),
                    other = e.source === selectedId ? target : source;
                  return (
                    other && (
                      <button key={e.id} onClick={() => choose(other.id)}>
                        <strong>{source?.name}</strong>
                        <span>
                          {RELATIONS[e.relation] ||
                            e.relation.toLowerCase().replaceAll("_", " ")}
                        </span>
                        <strong>{target?.name}</strong>
                        {e.explanation && <small>{e.explanation}</small>}
                      </button>
                    )
                  );
                })}
              </div>
              <h3>Source record IDs</h3>
              <div className="source-tags">
                {selected.source_ids.map((id) => (
                  <span key={id}>{id}</span>
                ))}
              </div>
              {onExplore && (
                <button
                  className="button"
                  onClick={() => onExplore(selected.id)}
                >
                  <GitBranch size={16} />
                  Explore neighbors
                </button>
              )}
            </>
          )}
        </aside>
      </div>
    </div>
  );
}
