import {
  FileText,
  MessageSquareText,
  Users,
  Upload,
  ShieldCheck,
  GitBranch,
} from "lucide-react";

export default function DataGuide() {
  return (
    <div className="data-guide">
      <div className="panel guide-intro">
        <span className="eyebrow">WHAT IS CONNECTED TODAY</span>
        <h2>Your workbook is the source.</h2>
        <p>
          Lore currently reads the supplied Excel workbook and records you
          submit as JSON. The workbook contains sample documents, messages,
          meeting notes, tasks, people, and projects. It does not fetch your
          live Slack messages, Google Docs, calendar, audio, or video.
        </p>
      </div>
      <div className="source-explain-grid">
        {[
          {
            Icon: MessageSquareText,
            title: "Slack / chat messages",
            sheet: "Messages sheet",
            description:
              "Imported message text, author, channel, timestamp, and project. No Slack account is connected.",
          },
          {
            Icon: FileText,
            title: "Documents",
            sheet: "Documents sheet",
            description:
              "Imported document text, approval status, and revision links. No Google Docs account is connected.",
          },
          {
            Icon: Users,
            title: "Meeting notes",
            sheet: "Meetings sheet",
            description:
              "Imported written meeting summaries and references. Lore does not record, transcribe, or join meetings.",
          },
        ].map(({ Icon, title, sheet, description }) => (
          <section className="panel" key={title}>
            <Icon size={25} />
            <h3>{title}</h3>
            <span className="guide-chip">Workbook import</span>
            <p>{description}</p>
            <strong>{sheet}</strong>
          </section>
        ))}
      </div>
      <section className="panel guide-intro">
        <h2>How a record becomes an answer</h2>
        <ol className="ingestion-steps">
          <li>
            <Upload />
            <div>
              <h3>Import</h3>
              <p>
                Sign in as Admin, open Manage data, select Import records,
                choose your participant .xlsx workbook, and click Import
                workbook. The bundled workbook is already imported on a fresh
                setup. You can also paste a typed JSON batch under Add source
                records.
              </p>
            </div>
          </li>
          <li>
            <ShieldCheck />
            <div>
              <h3>Check and organize</h3>
              <p>
                The backend validates rows, preserves source IDs, and reports
                duplicates or errors. It extracts supported decision fields,
                approval, dates, reasons, and references using deterministic
                rules. A new suggestion does not become an approval.
              </p>
            </div>
          </li>
          <li>
            <GitBranch />
            <div>
              <h3>Connect</h3>
              <p>
                Records and extracted facts are stored in the database.
                Relationships connect decisions to documents, people, reasons,
                and constraints. Each graph card is one item; each line is a
                recorded relationship. The graph can be rebuilt from stored
                records.
              </p>
            </div>
          </li>
          <li>
            <MessageSquareText />
            <div>
              <h3>Retrieve and explain</h3>
              <p>
                When you ask a question, Lore searches the imported records,
                filters them by your account’s access and chosen date, and
                checks authority and revisions. It returns the supported answer
                with original evidence. It does not contact Slack or Docs during
                your query.
              </p>
            </div>
          </li>
        </ol>
      </section>
      <section className="panel guide-intro">
        <h2>Try it yourself</h2>
        <p>
          Choose Staff and ask “Why did the payment service select CockroachDB?”
          Open its evidence to see DEMO-D2. In Knowledge graph, select that
          decision and follow its document, reason, and owner connections. These
          are different views of the same imported information.
        </p>
        <h3>Want to import changes?</h3>
        <p>
          As Admin, re-upload the same workbook to see duplicate counts, or
          submit a new JSON record with a unique ID. Review the import result,
          then query its project. To preserve history, changed content needs a
          new record ID; use an explicit supersession link for an approved
          replacement.
        </p>
        <h3>What would live integrations need?</h3>
        <p>
          Slack, document, and meeting integrations would need their own
          authorized connectors, field mapping, access rules, and sync logic for
          updates and deletions. Those connectors are not implemented in this
          version.
        </p>
      </section>
    </div>
  );
}
