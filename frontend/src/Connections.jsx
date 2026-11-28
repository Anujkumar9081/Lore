import { useEffect, useState } from "react";
import { BusyButton, Notice, ProjectField } from "./components";

export default function Connections({
  call,
  projects,
  project,
  setProject,
  onUpdated,
  onImported,
  onlyProvider,
}) {
  const [slack, setSlack] = useState(null);
  const [repo, setRepo] = useState("");
  const [token, setToken] = useState("");
  const [channel, setChannel] = useState("");
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const [job, setJob] = useState(null);
  const [feedbackProvider, setFeedbackProvider] = useState("slack");

  async function checkSlack(signal) {
    const response = await call("/api/connections/slack", { signal });
    if (!signal?.aborted) setSlack(response.data);
  }

  useEffect(() => {
    const controller = new AbortController();
    checkSlack(controller.signal).catch((e) => {
      if (!controller.signal.aborted) setError(e.message);
    });
    return () => controller.abort();
  }, [call]);

  async function perform(label, action) {
    setBusy(label);
    setFeedbackProvider(label === "github" ? "github" : "slack");
    setError("");
    try {
      await action();
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy("");
    }
  }

  function authorize() {
    const popup = window.open("about:blank", "_blank");
    if (!popup) {
      setError("Allow pop-ups for Lore, then try again.");
      return;
    }
    popup.opener = null;
    void perform("authorize", async () => {
      try {
        const r = await call("/api/connections/slack/authorize", {
          method: "POST",
        });
        popup.location.replace(r.data.url);
      } catch (e) {
        popup.close();
        throw e;
      }
    });
  }

  function importSource(event, provider, body) {
    event.preventDefault();
    setJob(null);
    void perform(provider, async () => {
      try {
        const r = await call(`/api/connections/${provider}/import`, {
          method: "POST",
          body: { ...body, project_id: project },
        });
        setJob({ ...r.data, provider, project });
        onUpdated();
      } finally {
        if (provider === "github") setToken("");
      }
    });
  }

  function feedback(provider) {
    return (
      <div className="connection-feedback">
        {busy === provider && (
          <p role="status">
            Reading {provider === "github" ? "GitHub" : "Slack"} records…
          </p>
        )}
        {feedbackProvider === provider && <Notice>{error}</Notice>}
        {job?.provider === provider && (
          <div role="status">
            <p>
              <strong>{job.counts.inserted} added</strong> ·{" "}
              {job.counts.duplicates} already imported · {job.counts.rejected}{" "}
              rejected.
            </p>
            {Object.values(job.counts).every((count) => count === 0) && (
              <p>
                {provider === "github"
                  ? "GitHub returned no importable records for this repository."
                  : "Slack returned no importable messages for this channel."}
              </p>
            )}
            {job.issues.length > 0 && (
              <ul>
                {job.issues.map((issue, i) => (
                  <li key={i}>{issue.error}</li>
                ))}
              </ul>
            )}
            {job.counts.inserted + job.counts.duplicates > 0 && (
              <button
                type="button"
                className="button"
                onClick={() => {
                  setProject(job.project);
                  onImported(provider);
                }}
              >
                View imported activity
              </button>
            )}
          </div>
        )}
      </div>
    );
  }

  return (
    <div className="data-overview connection-workspace">
      <div className="panel padded-panel">
        <h2>Choose where records go</h2>
        <p>
          Imports copy a batch of recent records into this project. Access starts
          with your Lore account. You can share selected imports from the Slack or
          GitHub page.
        </p>
        <ProjectField
          projects={projects}
          value={project}
          onChange={setProject}
        />
      </div>
      {onlyProvider !== "slack" && (
        <section className="panel padded-panel">
          <h2>GitHub</h2>
          <p>
            Import recent issue and pull request descriptions from an
            organization or personal repository. Public repositories need only
            the URL. If there are no discussions, Lore tries the public README.
          </p>
          <form
            onSubmit={(e) => importSource(e, "github", { url: repo, token })}
          >
            <label className="field">
              <span>Repository URL</span>
              <input
                type="url"
                placeholder="https://github.com/organization/repository"
                value={repo}
                onChange={(e) => setRepo(e.target.value)}
                required
                maxLength={350}
              />
            </label>
            <details>
              <summary>Authorization for a private repository</summary>
              <p>
                Use a fine-grained token for the selected repository with
                read-only Issues and Pull requests permissions. Lore uses it for
                this request only.
              </p>
              <label className="field">
                <span>GitHub token</span>
                <input
                  type="password"
                  value={token}
                  onChange={(e) => setToken(e.target.value)}
                  autoComplete="off"
                  maxLength={500}
                />
              </label>
            </details>
            <BusyButton
              type="submit"
              busy={busy === "github"}
              disabled={Boolean(busy) || !project}
            >
              {busy === "github"
                ? "Importing from GitHub…"
                : "Import GitHub records"}
            </BusyButton>
            {feedback("github")}
          </form>
        </section>
      )}
      {onlyProvider !== "github" && (
        <section className="panel padded-panel">
          <h2>Slack</h2>
          <p>
            Authorize Lore in Slack, invite its bot to the channel, then import
            recent messages using the channel ID.
          </p>
          <p role="status">
            {!slack
              ? "Checking Slack setup…"
              : slack.workspace
                ? `Connected to ${slack.workspace}`
                : slack.bot_configured
                  ? "Local bot token configured"
                  : "Slack authorization needed"}
          </p>
          {slack?.oauth_configured && (
            <div className="connection-actions">
              <button
                className="button"
                onClick={authorize}
                disabled={Boolean(busy)}
              >
                Connect Slack
              </button>
              <button
                className="button"
                onClick={() => perform("status", () => checkSlack())}
                disabled={Boolean(busy)}
              >
                Check Slack connection
              </button>
              {slack.workspace && (
                <button
                  className="button"
                  disabled={Boolean(busy)}
                  onClick={() =>
                    perform("disconnect", async () => {
                      await call("/api/connections/slack/disconnect", {
                        method: "POST",
                      });
                      await checkSlack();
                    })
                  }
                >
                  Disconnect Slack session
                </button>
              )}
            </div>
          )}
          {!slack?.oauth_configured && (
            <p>
              To enable Connect Slack, configure a Slack app with an HTTPS
              callback. For localhost, set a Slack bot token in the backend.{" "}
              <a href="/docs#/connections" target="_blank" rel="noreferrer">
                Connection API
              </a>
            </p>
          )}
          <form onSubmit={(e) => importSource(e, "slack", { channel })}>
            <label className="field">
              <span>Slack channel ID</span>
              <input
                value={channel}
                onChange={(e) => setChannel(e.target.value)}
                placeholder="C0123456789"
                maxLength={32}
                required
              />
            </label>
            <BusyButton
              type="submit"
              busy={busy === "slack"}
              disabled={
                Boolean(busy) ||
                !project ||
                !(slack?.workspace || slack?.bot_configured)
              }
            >
              {busy === "slack"
                ? "Importing from Slack…"
                : "Import Slack messages"}
            </BusyButton>
            {feedback("slack")}
          </form>
        </section>
      )}
      <p className="muted">
        Imports are snapshots. Run another import to copy newer records.
        Disconnecting Slack ends the session. Existing imports remain in Lore.
      </p>
    </div>
  );
}
