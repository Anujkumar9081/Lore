import re
from sqlalchemy import select
from app.models import Project, SourceRecord
from app.services.embeddings import embed

STOP_WORDS = set(
    "what why who when where how is was the a an for of to in on and or with current currently approved decision decisions change changed before after did does it please tell me modify service project task architecture explain show all any there do we use using used should".split()
)
SYNONYMS = {
    "db": "database",
    "postgres": "postgresql",
    "retention": "retention period",
    "release": "release window",
    "rollout": "rollout region",
    "reviewers": "review requirement",
}


def terms(text):
    words = re.findall(r"[\w]+", text.casefold())
    return set(words) - STOP_WORDS


def interpret(db, query, sources):
    project_ids = {s.project_id for s in sources.values()}
    projects = list(db.scalars(select(Project).where(Project.id.in_(project_ids))))
    if query.project_id:
        selected = [p for p in projects if p.id == query.project_id]
    else:
        q = query.question.lower()
        selected = [
            p
            for p in projects
            if p.id.lower() in q or p.name.lower() in q or any(a.lower() in q for a in p.aliases)
        ]
        if not selected:
            scores = {p.id: len(terms(p.name) & terms(q)) for p in projects}
            best = max(scores.values(), default=0)
            selected = [p for p in projects if scores[p.id] == best] if best else []
    return selected


def relevant_topics(query, decisions, projects):
    if query.topic:
        return {d.topic for d in decisions if d.topic == query.topic.lower().strip()}
    question = query.question.lower()
    for key, value in SYNONYMS.items():
        question = re.sub(r"\b" + re.escape(key) + r"\b", value, question)
    topics = {d.topic for d in decisions if d.topic in question}
    if topics:
        return topics
    query_terms = terms(question)
    for p in projects:
        query_terms -= terms(p.name)
        query_terms.discard(p.id.lower())
    if not query_terms or re.search(
        r"\b(history|context|decisions|everything|constraints|ownership|owner|responsible|tasks|handover|previously|migration)\b",
        question,
    ):
        return {d.topic for d in decisions}
    scores = {}
    for d in decisions:
        score = len(query_terms & terms(d.topic + " " + d.selected_value + " " + (d.rationale or "")))
        scores[d.topic] = max(scores.get(d.topic, 0), score)
    return {topic for topic, score in scores.items() if score > 0}


def rank_sources(db, question, sources, limit):
    """Similarity ranks only ACL-approved candidates; it never decides authority."""
    qterms = terms(question)
    scores = {sid: len(qterms & terms(source.title + " " + source.body)) for sid, source in sources.items()}
    vector = embed(question)
    if vector is not None and sources:
        if db.bind.dialect.name == "postgresql":
            rows = db.execute(
                select(SourceRecord.id, SourceRecord.embedding.cosine_distance(vector))
                .where(SourceRecord.id.in_(sources), SourceRecord.embedding.is_not(None))
                .order_by(SourceRecord.embedding.cosine_distance(vector))
                .limit(limit)
            )
            for sid, distance in rows:
                scores[sid] += max(0, 1 - distance)
        else:
            for sid, source in sources.items():
                if source.embedding:
                    scores[sid] += max(0, sum(a * b for a, b in zip(vector, source.embedding)))
    return [
        sources[sid] for sid in sorted(scores, key=lambda sid: (-scores[sid], sid))[:limit] if scores[sid] > 0
    ]
