import { useEffect, useState } from "react";
import { Notice } from "./components";

export default function SourceAccess({ call, selection, staff = false }) {
  const [accounts, setAccounts] = useState([]);
  const [accountId, setAccountId] = useState("");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const endpoint = staff ? "/api/source-staff" : "/api/source-agents";
  const accountType = staff ? "Staff" : "Agent";
  useEffect(() => {
    const controller = new AbortController();
    call(endpoint, { signal: controller.signal })
      .then(({ data }) => {
        if (!controller.signal.aborted)
          setAccounts(staff ? data.accounts : data.agents);
      })
      .catch((e) => {
        if (!controller.signal.aborted) setError(e.message);
      });
    return () => controller.abort();
  }, [call, endpoint, staff]);

  async function update(grant) {
    setBusy(true);
    setError("");
    setMessage("");
    try {
      const { data } = await call(endpoint + "/access", {
        method: "POST",
        body: {
          provider: selection.provider,
          source: selection.source,
          [staff ? "user_id" : "agent_id"]: accountId,
          grant,
        },
      });
      setMessage(
        grant
          ? `This account can read ${data.records} current records from this source within its project scope.`
          : `Access removed from ${data.changed} records.`,
      );
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <details className="panel padded-panel">
      <summary>
        {staff ? "Share with staff" : `Agent access to ${selection.source}`}
      </summary>
      <p>
        Choose an account to share the current imported records for{" "}
        <strong>{selection.source}</strong>. New records require a separate
        grant.
      </p>
      <label className="field">
        <span>{accountType} account</span>
        <select
          value={accountId}
          onChange={(e) => {
            setAccountId(e.target.value);
            setMessage("");
            setError("");
          }}
          disabled={busy}
        >
          <option value="">Choose an account</option>
          {accounts.map((account) => (
            <option key={account.id} value={account.id}>
              {account.name}
            </option>
          ))}
        </select>
      </label>
      <div className="connection-actions">
        <button
          className="button"
          disabled={busy || !accountId}
          onClick={() => update(true)}
        >
          Grant read access
        </button>
        <button
          className="button"
          disabled={busy || !accountId}
          onClick={() => update(false)}
        >
          Revoke access
        </button>
      </div>
      <Notice>{error}</Notice>
      {message && <p role="status">{message}</p>}
    </details>
  );
}
