from collections import defaultdict, deque
from hashlib import sha256
from neo4j import GraphDatabase, Query as CypherQuery
from sqlalchemy import select, update
from app.models import Employee, GraphEdge, GraphOutbox, Project, SourceRecord
from app.schemas import GraphView
from app.services.activity import discussion_links, origin
from app.services.evidence import redact
from app.services.extraction import topic_id
from app.services.permissions import allowed_source_ids, authorized_sources, is_workbook_source
from app.services.resolver import visible_decisions
from app.timeutils import utcnow

LABELS = {
    "Document",
    "Message",
    "Meeting",
    "Task",
    "Decision",
    "Proposal",
    "Project",
    "Employee",
    "DecisionTopic",
    "Reason",
    "Constraint",
}
RELATIONS = {
    "RELATED_TO",
    "AUTHORED_BY",
    "SUPPORTED_BY",
    "ASSIGNED_TO",
    "OWNED_BY",
    "APPROVED_BY",
    "SUPERSEDES",
    "REVOKES",
    "MENTIONED_IN",
    "JUSTIFIED_BY",
    "CONSTRAINED_BY",
    "CONFLICTS_WITH",
    "LINKS_TO",
}


def graph_data(db, sources):
    ids = set(sources)
    nodes = {
        s.id: {"id": s.id, "label": s.kind.title(), "name": redact(s.title), "source_ids": [s.id]}
        for s in sources.values()
    }
    for sid, source in sources.items():
        provider = origin(source).get("provider")
        if provider in {"Slack", "GitHub"}:
            nodes[sid]["provider"] = provider
    pids = {s.project_id for s in sources.values()}
    for project in db.scalars(select(Project).where(Project.id.in_(pids))):
        nodes[project.id] = {
            "id": project.id,
            "label": "Project",
            "name": project.name,
            "source_ids": sorted(s.id for s in sources.values() if s.project_id == project.id),
        }
    for d in visible_decisions(db, sources):
        nodes[d.id] = {
            "id": d.id,
            "label": "Decision" if d.approval_status == "APPROVED" else "Proposal",
            "name": redact(d.topic + ": " + d.selected_value),
            "source_ids": d.source_ids,
            "approval_status": d.approval_status,
        }
        tid = topic_id(d.project_id, d.topic)
        if tid not in nodes:
            nodes[tid] = {
                "id": tid,
                "label": "DecisionTopic",
                "name": redact(d.topic),
                "source_ids": list(d.source_ids),
            }
    edges = []
    for edge in db.scalars(select(GraphEdge).where(GraphEdge.project_id.in_(pids))):
        if not set(edge.source_ids) <= ids:
            continue
        for nid in [edge.source_node, edge.target_node]:
            if nid not in nodes:
                if employee := db.get(Employee, nid):
                    nodes[nid] = {
                        "id": nid,
                        "label": "Employee",
                        "name": employee.name,
                        "source_ids": edge.source_ids,
                    }
        if edge.source_node in nodes and edge.target_node in nodes:
            edges.append(
                {
                    "id": edge.id,
                    "source": edge.source_node,
                    "target": edge.target_node,
                    "relation": edge.relation,
                    "source_ids": edge.source_ids,
                }
            )
    for d in visible_decisions(db, sources):
        for label, relation, values in [
            ("Reason", "JUSTIFIED_BY", [d.rationale] if d.rationale else []),
            ("Constraint", "CONSTRAINED_BY", d.constraints),
        ]:
            for value in values:
                nid = label.upper() + "-" + sha256(f"{d.id}:{value}".encode()).hexdigest()[:20]
                nodes[nid] = {"id": nid, "label": label, "name": redact(value), "source_ids": d.source_ids}
                eid = sha256(f"{d.id}:{nid}".encode()).hexdigest()
                edges.append(
                    {
                        "id": eid,
                        "source": d.id,
                        "target": nid,
                        "relation": relation,
                        "source_ids": d.source_ids,
                    }
                )
    edges.extend(discussion_links(sources))
    return list(nodes.values()), edges


class GraphStore:
    def __init__(self, settings):
        self.database = settings.neo4j_database
        self.driver = (
            GraphDatabase.driver(
                settings.neo4j_uri,
                auth=(settings.neo4j_user, settings.neo4j_password),
                connection_timeout=3,
                max_transaction_retry_time=3,
            )
            if settings.neo4j_uri
            else None
        )

    def close(self):
        if self.driver:
            self.driver.close()

    def ping(self):
        if self.driver:
            self.driver.verify_connectivity()
        return bool(self.driver)

    def write(self, nodes, edges):
        if not self.driver:
            return False
        self.driver.execute_query(
            "CREATE CONSTRAINT entity_id IF NOT EXISTS FOR (n:Entity) REQUIRE n.id IS UNIQUE",
            database_=self.database,
        )

        def transaction(tx):
            groups = defaultdict(list)
            for node in nodes:
                if node["label"] in LABELS:
                    groups[node["label"]].append(node)
            for label, rows in groups.items():
                tx.run(
                    f"UNWIND $rows AS row MERGE (n:Entity {{id: row.id}}) SET n:{label}, n.name=row.name, n.source_ids=row.source_ids",
                    rows=rows,
                ).consume()
            # Each derived node is wholly rewritten in the same Neo4j transaction.
            tx.run(
                "UNWIND $ids AS id MATCH (n:Entity {id: id})-[r]->() DELETE r",
                ids=[n["id"] for n in nodes if n["label"] not in {"Employee", "Project", "DecisionTopic"}],
            ).consume()
            relations = defaultdict(list)
            for edge in edges:
                if edge["relation"] in RELATIONS:
                    relations[edge["relation"]].append(edge)
            for relation, rows in relations.items():
                tx.run(
                    f"UNWIND $rows AS row MATCH (a:Entity {{id: row.source}}), (b:Entity {{id: row.target}}) "
                    f"MERGE (a)-[r:{relation} {{id: row.id}}]->(b) SET r.source_ids=row.source_ids",
                    rows=rows,
                ).consume()

        with self.driver.session(database=self.database) as session:
            session.execute_write(transaction)
        return True

    def neighborhood(self, seed_ids, allowed_ids, depth=2, limit=500):
        if not self.driver:
            return None
        # Depth is a fixed allowlisted integer. Every path segment is permission-filtered.
        depth = max(1, min(int(depth), 3))
        query = CypherQuery(
            f"MATCH p=(a:Entity)-[*0..{depth}]-(b:Entity) WHERE a.id IN $seeds "
            "AND all(r IN relationships(p) WHERE all(s IN r.source_ids WHERE s IN $allowed)) "
            "AND all(n IN nodes(p) WHERE any(s IN n.source_ids WHERE s IN $allowed)) "
            "RETURN DISTINCT b.id AS id LIMIT $limit",
            timeout=3.0,
        )
        rows, _, _ = self.driver.execute_query(
            query,
            seeds=seed_ids,
            allowed=sorted(allowed_ids),
            limit=limit,
            database_=self.database,
            routing_="r",
        )
        return {row["id"] for row in rows}


def drain_outbox(db, store, batch_size=200):
    if not store.driver:
        return {"synced": 0, "mode": "disabled"}
    pending = list(db.scalars(select(GraphOutbox).where(GraphOutbox.status != "SYNCED").limit(batch_size)))
    if not pending:
        return {"synced": 0, "mode": "neo4j"}
    ids = [p.source_id for p in pending]
    generations = {p.source_id: p.generation for p in pending}
    pids = set(db.scalars(select(SourceRecord.project_id).where(SourceRecord.id.in_(ids))))
    sources = {s.id: s for s in db.scalars(select(SourceRecord).where(SourceRecord.project_id.in_(pids)))}
    nodes, edges = graph_data(db, sources)
    error = None
    try:
        store.write(nodes, edges)
    except Exception as exc:
        error = type(exc).__name__  # Driver errors may include sensitive Cypher params: never persist those.
    for row in pending:
        # An ingestion that races with graph synchronization must leave a newer
        # generation pending. SQL commit and graph commit are never claimed atomic.
        db.execute(
            update(GraphOutbox)
            .where(
                GraphOutbox.source_id == row.source_id, GraphOutbox.generation == generations[row.source_id]
            )
            .values(
                attempts=GraphOutbox.attempts + 1,
                status="RETRY" if error else "SYNCED",
                error=error,
                updated_at=utcnow(),
            )
        )
    db.commit()
    return {"synced": 0 if error else len(pending), "mode": "neo4j", "error": error}


def graph_view(
    db,
    user,
    store,
    project_id=None,
    entity_id=None,
    depth=2,
    limit=100,
    as_of=None,
    linked_only=False,
    focus_id=None,
    workbook_only=False,
):
    sources = {s.id: s for s in authorized_sources(db, user, as_of, project_id)}
    if workbook_only:
        sources = {sid: source for sid, source in sources.items() if is_workbook_source(source)}
    nodes, edges = graph_data(db, sources)
    storage = "postgres_projection"
    if linked_only:
        # Derive from authorized records so cross-project links work even before Neo4j catches up.
        links = [edge for edge in edges if edge["relation"] == "LINKS_TO"]
        if focus_id:
            links = [edge for edge in links if focus_id in (edge["source"], edge["target"])]
        selected = set()
        shown = []
        for edge in links:
            endpoints = {edge["source"], edge["target"]}
            if len(selected | endpoints) <= limit and len(shown) < limit * 5:
                selected |= endpoints
                shown.append(edge)
        final = allowed_source_ids(db, user, as_of, project_id)
        shown = [edge for edge in shown if set(edge["source_ids"]) <= final]
        selected = {sid for edge in shown for sid in edge["source_ids"]}
        return GraphView(
            nodes=[n for n in nodes if n["id"] in selected],
            edges=shown,
            truncated=len(shown) < len(links),
            storage=storage,
        )
    if entity_id:
        node_ids = {n["id"] for n in nodes}
        if entity_id not in node_ids:
            return GraphView(nodes=[], edges=[], truncated=False, storage=storage)
        selected = None
        try:
            selected = store.neighborhood([entity_id], set(sources), depth, limit + 1)
            if selected:
                storage = "neo4j"
        except Exception:
            pass
        if not selected:
            adjacency = defaultdict(set)
            for e in edges:
                adjacency[e["source"]].add(e["target"])
                adjacency[e["target"]].add(e["source"])
            selected, queue = {entity_id}, deque([(entity_id, 0)])
            while queue and len(selected) <= limit:
                nid, level = queue.popleft()
                if level >= depth:
                    continue
                for neighbor in sorted(adjacency[nid]):
                    if neighbor not in selected:
                        selected.add(neighbor)
                        queue.append((neighbor, level + 1))
                        if len(selected) > limit:
                            break
        nodes = [n for n in nodes if n["id"] in selected]
    truncated = len(nodes) > limit
    nodes = sorted(nodes, key=lambda n: (n["id"] != entity_id, n["id"]))[:limit]
    selected = {n["id"] for n in nodes}
    edges = [e for e in edges if e["source"] in selected and e["target"] in selected]
    final = allowed_source_ids(db, user, as_of, project_id)
    if any(not set(e["source_ids"]) <= final for e in edges):
        return GraphView(nodes=[], edges=[], truncated=False, storage=storage)
    return GraphView(
        nodes=nodes, edges=edges[: limit * 5], truncated=truncated or len(edges) > limit * 5, storage=storage
    )
