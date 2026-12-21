import { Database } from "lucide-react";

const labels = {
  amount_paise: "Amount (INR)",
  employee_id: "Employee ID",
  claim_id: "Claim ID",
  ticket_id: "Ticket ID",
  purchase_order_id: "Purchase order ID",
};

function labelFor(key) {
  if (labels[key]) return labels[key];
  const label = key.replace(/_/g, " ").replace(/\bpaise\b/g, "(INR)");
  return label.charAt(0).toUpperCase() + label.slice(1);
}

function displayValue(value, field) {
  if (value == null) return "Not available";
  if (typeof value === "number" && field.endsWith("_paise")) {
    return new Intl.NumberFormat("en-IN", {
      style: "currency", currency: "INR",
    }).format(value / 100);
  }
  if (typeof value === "boolean") return value ? "Yes" : "No";
  return String(value);
}

function RecordValue({ value, field = "" }) {
  if (Array.isArray(value)) {
    return value.length ? (
      <ul className="space-y-2">
        {value.map((item, index) => (
          <li key={index} className="rounded-md border border-slate-100 p-2">
            <RecordValue value={item} field={field} />
          </li>
        ))}
      </ul>
    ) : <span className="text-slate-500">No records</span>;
  }
  if (value && typeof value === "object") {
    return (
      <dl className="space-y-2">
        {Object.entries(value).map(([key, item]) => (
          <div key={key} className="min-w-0">
            <dt className="font-medium text-slate-500">{labelFor(key)}</dt>
            <dd className="mt-0.5 break-words text-slate-800">
              <RecordValue value={item} field={key} />
            </dd>
          </div>
        ))}
      </dl>
    );
  }
  return <span className="break-words">{displayValue(value, field)}</span>;
}

export default function BusinessEvidence({ sources }) {
  if (!Array.isArray(sources)) return null;
  const records = sources.filter(
    (source) => source && source.data != null
      && (!source.status || source.status === "success")
  );
  if (!records.length) return null;

  return (
    <section className="mt-4 border-t border-slate-200 pt-3">
      <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-500">
        Business evidence
      </h3>
      <p className="mt-1 text-xs text-slate-500">
        Structured records saved with this answer, not a live refresh.
      </p>
      <div className="mt-3 space-y-2">
        {records.map((source, index) => {
          const provenance = source.provenance || {};
          const parameters = source.parameters || provenance.lookup_parameters;
          return (
            <details key={index} className="rounded-lg border border-emerald-200 bg-white p-3 text-xs">
              <summary className="cursor-pointer font-semibold text-emerald-800">
                {source.tool_name || "Business record"}
              </summary>
              <div className="mt-3 flex flex-wrap items-center gap-2 text-slate-600">
                <Database size={14} className="shrink-0 text-emerald-700" />
                <span>{provenance.source || "Business object"}</span>
                {provenance.synthetic === true && (
                  <span className="rounded-md bg-amber-50 px-2 py-1 font-medium text-amber-800">Synthetic demo data</span>
                )}
                {source.agent_id && <span className="uppercase">{source.agent_id} agent</span>}
              </div>
              <div className="mt-3 rounded-md bg-slate-50 p-3">
                <RecordValue value={source.data} />
              </div>
              <div className="mt-3 space-y-1 break-words text-slate-600">
                {provenance.database && <p>Database: {provenance.database}</p>}
                {Array.isArray(provenance.tables) && provenance.tables.length > 0 && (
                  <p>Tables: {provenance.tables.join(", ")}</p>
                )}
                {provenance.retrieved_at && (
                  <p>Retrieved at: {new Date(provenance.retrieved_at).toLocaleString()}</p>
                )}
              </div>
              {parameters && Object.keys(parameters).length > 0 && (
                <div className="mt-3 border-t border-slate-100 pt-2">
                  <p className="mb-1 font-semibold text-slate-700">Lookup parameters</p>
                  <RecordValue value={parameters} />
                </div>
              )}
            </details>
          );
        })}
      </div>
    </section>
  );
}
