"""Read-only, bounded imports from GitHub and Slack."""

import hashlib
import json
import re
from base64 import b64decode
from datetime import datetime, timezone
from urllib.parse import urlencode, urlsplit

import httpx
from fastapi import HTTPException

from app.schemas import RecordInput

GITHUB_REPO = re.compile(r"https://github\.com/([\w-]+)/([\w.-]+)/?", re.ASCII)
SLACK_CHANNEL = re.compile(r"[CG][A-Z0-9]{8,30}")
SLACK_SCOPES = "channels:history,groups:history"
LIMIT = 15
MAX_RESPONSE = 2_000_000


def provider_json(provider, path, *, token=None, params=None, data=None, auth=None, allow_missing=False):
    base = {"GitHub": "https://api.github.com", "Slack": "https://slack.com/api"}[provider]
    headers = {"Accept": "application/vnd.github+json"} if provider == "GitHub" else {}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    try:
        with httpx.stream(
            "POST" if data is not None else "GET",
            base + path,
            headers=headers,
            params=params,
            data=data,
            auth=auth,
            timeout=10,
            follow_redirects=False,
        ) as response:
            if (
                response.status_code == 429
                or response.headers.get("X-RateLimit-Remaining") == "0"
                and response.is_error
            ):
                raise HTTPException(429, f"{provider} rate limit reached. Try again later.")
            if allow_missing and response.status_code == 404:
                return None
            if not response.is_success:
                raise HTTPException(
                    502, f"{provider} could not read this source. Check its URL or permissions."
                )
            payload = bytearray()
            for chunk in response.iter_bytes():
                payload.extend(chunk)
                if len(payload) > MAX_RESPONSE:
                    raise HTTPException(502, f"{provider} response exceeded the import size limit.")
        result = json.loads(payload)
    except (httpx.HTTPError, ValueError):
        raise HTTPException(502, f"{provider} did not return a usable response.") from None
    if provider == "Slack" and (not isinstance(result, dict) or not result.get("ok")):
        error = result.get("error") if isinstance(result, dict) else None
        if error in {"not_in_channel", "channel_not_found"}:
            raise HTTPException(422, "Slack cannot read this channel. Check the ID and invite the Lore bot.")
        if error == "missing_scope":
            raise HTTPException(
                422, "The Slack app needs channel history permission. Reinstall it after adding scopes."
            )
        raise HTTPException(
            502, "Slack rejected this request. Check the app installation and its permissions."
        )
    return result


def github_records(url, token):
    match = GITHUB_REPO.fullmatch(url.strip())
    if not match or match[2] in {".", ".."}:
        raise HTTPException(422, "Enter a repository URL like https://github.com/organization/repository.")
    owner, repo = match.groups()
    repo = repo.removesuffix(".git")
    if not repo or repo in {".", ".."}:
        raise HTTPException(422, "Enter a GitHub repository URL.")
    path = f"/repos/{owner}/{repo}"
    metadata = provider_json("GitHub", path, token=token)
    repo_id = metadata["id"]
    label = metadata["full_name"]
    found_discussion = False
    for endpoint, type_name in (("issues", "Issue"), ("pulls", "Pull request")):
        items = provider_json(
            "GitHub",
            f"{path}/{endpoint}",
            token=token,
            params={"state": "all", "per_page": LIMIT, "sort": "updated", "direction": "desc"},
        )
        for item in items:
            if endpoint == "issues" and "pull_request" in item:
                continue
            number = item["number"]
            found_discussion = True
            yield {
                "key": f"{repo_id}:{endpoint}:{number}",
                "kind": "document",
                "title": f"GitHub {type_name.lower()} #{number}: {item['title']}",
                "body": item.get("body") or "",
                "timestamp": item["updated_at"],
                "original": {
                    "provider": "GitHub",
                    "source": label,
                    "url": f"https://github.com/{label}/{'pull' if endpoint == 'pulls' else 'issues'}/{number}",
                    "author": (item.get("user") or {}).get("login"),
                },
            }
    if not found_discussion and metadata.get("private") is False:
        readme = provider_json("GitHub", f"{path}/readme", allow_missing=True)
        if readme and readme.get("encoding") == "base64" and readme.get("content"):
            body = b64decode("".join(readme["content"].split()), validate=True).decode("utf-8")
            if body.strip():
                yield {
                    "key": f"{repo_id}:readme:{readme['sha']}",
                    "kind": "document",
                    "title": f"GitHub README: {label}",
                    "body": body,
                    "timestamp": metadata["created_at"],
                    "original": {
                        "provider": "GitHub",
                        "source": label,
                        "url": f"https://github.com/{label}#readme",
                    },
                }


def slack_authorize_url(settings, state):
    return "https://slack.com/oauth/v2/authorize?" + urlencode(
        {
            "client_id": settings.slack_client_id,
            "scope": SLACK_SCOPES,
            "redirect_uri": settings.slack_redirect_uri,
            "state": state,
        }
    )


def slack_oauth_configured(settings):
    uri = urlsplit(settings.slack_redirect_uri)
    return bool(
        settings.slack_client_id
        and settings.slack_client_secret.get_secret_value()
        and uri.scheme == "https"
        and uri.hostname
        and not uri.query
        and not uri.fragment
    )


def slack_exchange(settings, code):
    response = provider_json(
        "Slack",
        "/oauth.v2.access",
        data={"code": code, "redirect_uri": settings.slack_redirect_uri},
        auth=(settings.slack_client_id, settings.slack_client_secret.get_secret_value()),
    )
    token, team = response.get("access_token"), response.get("team") or {}
    if not token or response.get("token_type") != "bot" or not team.get("id") or response.get("expires_in"):
        raise HTTPException(
            422, "Use a workspace bot installation with token rotation disabled for this version of Lore."
        )
    return token, team


def slack_records(token, channel, team):
    if not SLACK_CHANNEL.fullmatch(channel):
        raise HTTPException(422, "Enter the Slack channel ID, beginning with C or G.")
    response = provider_json(
        "Slack", "/conversations.history", token=token, params={"channel": channel, "limit": LIMIT}
    )
    for message in response.get("messages", []):
        if message.get("type") != "message" or message.get("subtype") or not message.get("text"):
            continue
        ts = message["ts"]
        yield {
            "key": f"{team['id']}:{channel}:{ts}",
            "kind": "message",
            "title": f"Slack message in {channel}",
            "body": message["text"],
            "timestamp": datetime.fromtimestamp(
                float((message.get("edited") or {}).get("ts", ts)), timezone.utc
            ).isoformat(),
            "channel": channel,
            "original": {
                "provider": "Slack",
                "source": f"{team['name']} / {channel}",
                "author": message.get("user"),
                "external_id": ts,
            },
        }


def build_record(project_id, user_id, item):
    # Versioned snapshots preserve provenance and satisfy Lore's immutable source IDs.
    item = dict(item)
    external_key = item.pop("key")
    item["title"] = item["title"][:500]
    item["body"] = item["body"][:30000]
    digest = hashlib.sha256(
        json.dumps([project_id, user_id, external_key, item], sort_keys=True).encode()
    ).hexdigest()
    return RecordInput(
        id=f"{item['original']['provider'].upper()}-{digest[:32]}",
        project_id=project_id,
        visibility="Restricted",
        allowed_user_ids=[user_id],
        status="UNAPPROVED",
        **item,
    )
