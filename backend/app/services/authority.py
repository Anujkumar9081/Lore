def authority(decision, project, source):
    """Policy comes from project configuration, never semantic score or seniority."""
    if decision.approval_status not in {"APPROVED", "REVOKED"}:
        return False, "No explicit approval; suggestions cannot replace an approved decision."
    if source.kind != "document" or source.status not in {"APPROVED", "REVOKED"}:
        return False, "No authoritative structured document status."
    if project.approval_policy == "explicit_approver":
        if not decision.approved_by or decision.approved_by not in project.authorized_approvers:
            return False, "The record does not identify an authorized project approver."
        return True, "Explicit approval by a configured project approver."
    if project.approval_policy == "explicit_status":
        return (
            True,
            "The source document explicitly records approval; the dataset supplies no separate approver-authority policy.",
        )
    return False, "No recognized project approval policy."
