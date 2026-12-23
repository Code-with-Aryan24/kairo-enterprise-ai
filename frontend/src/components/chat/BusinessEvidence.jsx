import { ChevronDown, Database, Globe } from "lucide-react";

const labels = {
  amount_paise: "Amount (INR)",
  employee_id: "Employee ID",
  claim_id: "Claim ID",
  ticket_id: "Ticket ID",
  purchase_order_id: "Purchase order ID",
  business_partner_id: "Business partner ID",
  supplier_id: "Supplier ID",
  customer_id: "Customer ID",
};

function labelFor(key) {
  if (labels[key]) return labels[key];
  const label = key.replace(/_/g, " ").replace(/\bpaise\b/g, "(INR)");
  return label.charAt(0).toUpperCase() + label.slice(1);
}

function displayValue(value, field) {
  if (value == null || value === "") return "Not available";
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
            <dd className="mt-0.5 break-words font-medium text-slate-800">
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
    <section className="mt-5 border-t border-slate-100 pt-4">
      <h3 className="flex items-center gap-2 text-xs font-semibold text-slate-800">
        <Database size={15} className="text-emerald-700" aria-hidden="true" />
        Business evidence ({records.length})
      </h3>
      <p className="mt-1 text-xs text-slate-500">
        Structured records saved with this answer, not a live refresh.
      </p>
      <div className="mt-3 space-y-2">
        {records.map((source, index) => {
          const provenance = source.provenance || {};
          const parameters = source.parameters || provenance.lookup_parameters;
          const isSap = provenance.source_system === "sap_sandbox";
          const SourceIcon = isSap ? Globe : Database;
          const sourceLabel = provenance.source || "Business object";
          const toolLabel = isSap
            ? (source.tool_name === "list_sap_business_partners" ? "SAP business partners" : "SAP business partner")
            : (source.tool_name || "Business record");
          const tint = isSap ? "border-blue-200 bg-blue-50/50" : "border-emerald-200 bg-emerald-50/40";
          const iconColor = isSap ? "text-blue-700" : "text-emerald-700";
          return (
            <details key={index} className={`group rounded-lg border text-xs ${tint}`}>
              <summary className="flex cursor-pointer list-none items-center gap-2 rounded-lg p-3 [&::-webkit-details-marker]:hidden">
                <SourceIcon size={16} className={`shrink-0 ${iconColor}`} aria-hidden="true" />
                <span className="min-w-0 flex-1">
                  <span className="block break-words font-semibold text-slate-900">{toolLabel}</span>
                  <span className="mt-1 block break-words text-slate-600">{sourceLabel}{isSap ? " · Sandbox" : provenance.synthetic === true ? " · Synthetic demo data" : ""}</span>
                </span>
                <ChevronDown size={15} className="shrink-0 text-slate-600 transition group-open:rotate-180" aria-hidden="true" />
              </summary>
              <div className="rounded-b-lg border-t border-slate-200 bg-white p-3">
              <div className="flex flex-wrap items-center gap-2 text-slate-600">
                <SourceIcon size={14} className={`shrink-0 ${iconColor}`} aria-hidden="true" />
                <span>{sourceLabel}</span>
                {isSap && <span className="rounded-md bg-blue-50 px-2 py-1 font-medium text-blue-800">External API · Sandbox</span>}
                {!isSap && provenance.synthetic === true && (
                  <span className="rounded-md bg-amber-50 px-2 py-1 font-medium text-amber-800">Synthetic demo data</span>
                )}
                {source.agent_id && <span className="uppercase">{source.agent_id} agent</span>}
              </div>
              <div className="mt-3 rounded-lg border border-slate-100 bg-slate-50 p-3">
                <RecordValue value={source.data} />
              </div>
              <div className="mt-3 space-y-1 break-words text-slate-600">
                {isSap && <p className="font-medium text-blue-800">Sandbox demonstration records, not production SAP data.</p>}
                {isSap && provenance.protocol && <p>Protocol: {provenance.protocol}</p>}
                {isSap && provenance.api && <p>API: {provenance.api}</p>}
                {isSap && provenance.entity && <p>Entity: {provenance.entity}</p>}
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
              </div>
            </details>
          );
        })}
      </div>
    </section>
  );
}
