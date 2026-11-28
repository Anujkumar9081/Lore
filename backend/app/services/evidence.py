import json
import re
from app.schemas import Evidence
from app.timeutils import iso


def redact(text):
    text = re.sub(
        r"(?i)\b(api[_ -]?key|password|access[_ -]?token|secret)\s*[:=]\s*[^\s,;]+", r"\1=[REDACTED]", text
    )
    return re.sub(r"\bBearer\s+[A-Za-z0-9._-]+", "Bearer [REDACTED]", text)


def supports(decision, source):
    structured = source.raw.get("decision")
    if structured:
        return (
            structured.get("selected_value") == decision.selected_value
            and structured.get("topic", "").lower().strip() == decision.topic
        )
    return bool(decision.selected_value and decision.selected_value.casefold() in source.body.casefold())


def evidence_view(source, *, excerpt_limit=None):
    excerpt = source.body
    if source.raw.get("decision"):
        excerpt += "\nStructured fields: " + json.dumps(source.raw["decision"], ensure_ascii=False)
    excerpt = redact(excerpt)
    if excerpt_limit and len(excerpt) > excerpt_limit:
        excerpt = excerpt[:excerpt_limit] + "…"
    original = source.raw.get("original") or {}
    url = original.get("url")
    github_url = (
        url
        if isinstance(url, str)
        and re.fullmatch(
            r"https://github\.com/[A-Za-z0-9_-]+/[A-Za-z0-9_.-]+(?:(?:/issues|/pull)/[0-9]+|#readme)", url
        )
        else None
    )
    return Evidence(
        source_id=source.id,
        source_url=github_url,
        source_type=source.kind,
        title=redact(source.title),
        excerpt=excerpt,
        timestamp=iso(source.timestamp),
        recorded_at=iso(source.recorded_at),
    )


def supporting_sources(decision, sources):
    result = list(decision.source_ids)
    for source in sources.values():
        if source.kind != "meeting" or source.project_id != decision.project_id:
            continue
        if (
            re.search(r"\bSee\s+" + re.escape(decision.primary_source_id) + r"\b", source.body, re.I)
            and decision.selected_value.casefold() in source.body.casefold()
            and decision.topic.casefold() in source.body.casefold()
        ):
            result.append(source.id)
    return sorted(set(result))
