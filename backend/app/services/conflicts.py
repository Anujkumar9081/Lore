from collections import defaultdict


def detect_conflicts(current, decisions, states):
    groups, result = defaultdict(list), []
    for d in current:
        groups[(d.project_id, d.topic)].append(d)
    for key, approved in groups.items():
        if len({d.selected_value.casefold() for d in approved}) > 1:
            result.append(
                {
                    "kind": "CONTRADICTORY_APPROVED",
                    "resolved": False,
                    "decision_ids": sorted(d.id for d in approved),
                    "topic": key[1],
                    "explanation": "Incompatible approved decisions overlap; no valid supersession resolves them.",
                }
            )
        for d in decisions:
            if (d.project_id, d.topic) != key or d.id in {a.id for a in approved}:
                continue
            if any(d.selected_value.casefold() != a.selected_value.casefold() for a in approved):
                state = states[d.id]
                if state not in {"PROPOSED", "SUPERSEDED", "UNVERIFIED_APPROVAL"}:
                    continue
                result.append(
                    {
                        "kind": "APPROVED_VS_PROPOSAL" if state != "SUPERSEDED" else "CURRENT_VS_SUPERSEDED",
                        "resolved": True,
                        "decision_ids": [*[a.id for a in approved], d.id],
                        "topic": key[1],
                        "explanation": "An unapproved or superseded record does not override the effective approved decision.",
                    }
                )
    return result
