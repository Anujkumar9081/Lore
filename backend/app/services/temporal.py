def resolve_timeline(decisions, authority_ids, at):
    eligible = {
        d.id: d
        for d in decisions
        if d.id in authority_ids
        and d.valid_from
        and d.valid_from <= at
        and d.recorded_at
        and d.recorded_at <= at
        and (not d.approved_at or d.approved_at <= at)
    }
    superseded, revoked, ends, uncertainties = set(), set(), {}, []
    links = {
        d.id: d.supersedes_decision_id for d in eligible.values() if d.supersedes_decision_id in eligible
    }
    cyclic = set()
    for start in links:
        seen, node = [], start
        while node in links:
            if node in seen:
                cyclic.update(seen[seen.index(node) :])
                break
            seen.append(node)
            node = links[node]
    if cyclic:
        uncertainties.append(
            "Cyclic supersession evidence requires review; no winner was inferred from the cycle."
        )
    for d in eligible.values():
        target = eligible.get(d.supersedes_decision_id)
        if target and d.id not in cyclic and target.id not in cyclic and d.approval_status == "APPROVED":
            if (d.project_id, d.topic) != (
                target.project_id,
                target.topic,
            ) or d.valid_from <= target.valid_from:
                uncertainties.append(
                    "A supersession link has incompatible scope or time and was not applied."
                )
            else:
                superseded.add(target.id)
                ends[target.id] = min(ends.get(target.id, d.valid_from), d.valid_from)
        target = eligible.get(d.revokes_decision_id)
        if (
            target
            and d.approval_status == "REVOKED"
            and (d.project_id, d.topic) == (target.project_id, target.topic)
        ):
            if d.valid_from >= target.valid_from:
                revoked.add(target.id)
                ends[target.id] = min(ends.get(target.id, d.valid_from), d.valid_from)
    states = {}
    for d in decisions:
        state = d.approval_status
        if d.id in revoked:
            state = "REVOKED"
        elif d.id in superseded:
            state = "SUPERSEDED"
        elif d.valid_to and d.valid_to <= at:
            state = "EXPIRED"
        elif d.valid_from and d.valid_from > at:
            state = "SCHEDULED"
        elif d.approval_status == "APPROVED" and d.id not in authority_ids:
            state = "UNVERIFIED_APPROVAL"
        states[d.id] = state
    current = [d for d in eligible.values() if states[d.id] == "APPROVED"]
    return current, states, ends, uncertainties
