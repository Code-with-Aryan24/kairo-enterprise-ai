import { useEffect, useState } from "react";
import { Database, FileText, Search, ArrowRight, Layers, RefreshCw, CheckCircle2, AlertCircle } from "lucide-react";
import { Link } from "react-router-dom";
import PageHeader from "../components/common/PageHeader";
import { getDocuments } from "../services/api";

const DEPARTMENTS = { hr: "HR", finance: "Finance", it: "IT", sap: "SAP" };

export default function Knowledge() {
  const [documents, setDocuments] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [search, setSearch] = useState("");
  const [domainFilter, setDomainFilter] = useState("all");
  const [refreshKey, setRefreshKey] = useState(0);

  useEffect(() => {
    let active = true;
    getDocuments().then(data => {
      if (active) { setDocuments(data.documents || []); setError(""); }
    }).catch(err => {
      if (active) setError(err.message || "Unable to load knowledge sources.");
    }).finally(() => {
      if (active) setLoading(false);
    });
    return () => { active = false; };
  }, [refreshKey]);

  function refreshKnowledge() {
    setLoading(true);
    setError("");
    setRefreshKey(value => value + 1);
  }

  const indexed = documents.filter(doc => doc.indexed);
  const chunks = indexed.reduce((sum, doc) => sum + (Number(doc.chunk_count) || 0), 0);
  const coverage = documents.length ? Math.round(indexed.length / documents.length * 100) : 0;
  const visible = indexed.filter(doc =>
    (doc.filename || "").toLowerCase().includes(search.trim().toLowerCase()) &&
    (domainFilter === "all" || (domainFilter === "unclassified" ? !(doc.domains || []).length : (doc.domains || []).includes(domainFilter)))
  );
  const stats = [
    { label: "Knowledge sources", value: indexed.length.toLocaleString("en-IN"), icon: Database, accent: "bg-blue-50 text-blue-700" },
    { label: "Indexed chunks", value: chunks.toLocaleString("en-IN"), icon: Layers, accent: "bg-violet-50 text-violet-700" },
    { label: "Indexing coverage", value: `${coverage}%`, icon: CheckCircle2, accent: "bg-emerald-50 text-emerald-700" },
  ];

  return (
    <div className="mx-auto max-w-[1600px] space-y-5 p-4 sm:p-6 lg:p-8">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <PageHeader title="Knowledge" description="Browse indexed sources and choose the documents KAIRO retrieves from." />
        <button type="button" disabled={loading} onClick={refreshKnowledge} className="inline-flex items-center gap-2 rounded-lg border border-slate-200 bg-white px-4 py-2.5 text-sm font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"><RefreshCw size={16} className={loading ? "animate-spin" : ""} aria-hidden="true" /> Refresh</button>
      </div>

      {loading ? <p role="status" className="rounded-xl border border-slate-200 bg-white p-5 text-sm text-slate-600">Loading knowledge sources…</p> : error ? (
        <div role="alert" className="flex items-start gap-2 rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-800"><AlertCircle size={17} className="shrink-0" aria-hidden="true" />{error}</div>
      ) : (
        <>
          <div className="grid gap-3 sm:grid-cols-3">
            {stats.map(({ label, value, icon: Icon, accent }) => (
              <div key={label} className="min-w-0 rounded-xl border border-slate-200 bg-white p-4 sm:p-5">
                <div className="flex items-center justify-between gap-2"><p className="text-sm font-medium text-slate-600">{label}</p><span className={`rounded-lg p-2.5 ${accent}`}><Icon size={19} aria-hidden="true" /></span></div>
                <p className="mt-3 text-3xl font-semibold tracking-tight tabular-nums text-slate-900">{value}</p>
              </div>
            ))}
          </div>

          <section className="flex flex-wrap items-center justify-between gap-5 overflow-hidden rounded-2xl bg-[#0f172a] p-6 text-white sm:p-8">
            <div className="min-w-0">
              <div className="flex items-center gap-2 text-sm text-blue-200"><Database size={17} aria-hidden="true" /> All Enterprise Knowledge</div>
              <h2 className="mt-3 text-2xl font-semibold tracking-tight">Search the workspace.</h2>
              <p className="mt-2 text-sm leading-relaxed text-slate-300">Search across all {indexed.length} indexed documents, or choose a single source below.</p>
            </div>
            <Link to="/chat" className="kairo-primary-action inline-flex shrink-0 items-center gap-2 rounded-lg px-4 py-3 text-sm font-semibold">Open global chat <ArrowRight size={17} aria-hidden="true" /></Link>
          </section>

          <section aria-labelledby="sources-heading" className="rounded-2xl border border-slate-200 bg-white p-4 sm:p-5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 id="sources-heading" className="text-base font-semibold text-slate-900">Indexed knowledge sources</h2>
              <span className="text-xs text-slate-500">{visible.length} of {indexed.length} sources</span>
            </div>
            <div className="mt-4 flex flex-wrap gap-2">
              <label className="flex min-w-0 flex-1 items-center gap-2 rounded-lg border border-slate-200 bg-slate-50 px-3 py-2.5"><Search size={17} className="shrink-0 text-slate-400" aria-hidden="true" /><input type="search" aria-label="Search knowledge sources" value={search} onChange={e => setSearch(e.target.value)} placeholder="Search sources…" className="w-full min-w-0 bg-transparent text-sm text-slate-800" /></label>
              <select aria-label="Filter knowledge by department" value={domainFilter} onChange={e => setDomainFilter(e.target.value)} className="min-w-0 rounded-lg border border-slate-200 bg-white px-3 py-2.5 text-sm text-slate-700">
                <option value="all">All departments</option><option value="unclassified">Unclassified</option>
                {Object.entries(DEPARTMENTS).map(([id, name]) => <option key={id} value={id}>{name}</option>)}
              </select>
            </div>
            {(search.trim() || domainFilter !== "all") && <button type="button" onClick={() => { setSearch(""); setDomainFilter("all"); }} className="mt-3 text-xs font-medium text-blue-700 hover:underline">Clear filters</button>}
            <div className="mt-4 grid gap-3 md:grid-cols-2 2xl:grid-cols-3">
              {visible.map(doc => (
                <article key={doc.document_id} className="flex min-w-0 flex-col rounded-xl border border-slate-200 bg-white p-4">
                  <div className="flex items-start gap-3">
                    <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-lg bg-blue-50 text-blue-700"><FileText size={20} aria-hidden="true" /></div>
                    <h3 className="min-w-0 flex-1 break-all text-sm font-semibold text-slate-900">{doc.filename}</h3>
                    <span className="shrink-0 rounded-md bg-emerald-50 px-2 py-1 text-xs font-semibold text-emerald-800">Indexed</span>
                  </div>
                  <div className="mt-3 flex flex-wrap gap-1.5">
                    {(doc.domains || []).length ? doc.domains.map(id => <span key={id} className="rounded-md bg-blue-50 px-2 py-1 text-xs font-medium text-blue-700">{DEPARTMENTS[id] || id}</span>) : <span className="text-xs text-slate-500">Unclassified</span>}
                  </div>
                  <dl className="mt-4 grid grid-cols-2 gap-2 rounded-lg bg-slate-50 p-3 text-xs">
                    <div><dt className="text-slate-500">Searchable chunks</dt><dd className="mt-1 font-semibold text-slate-900">{doc.chunk_count ?? "Unknown"}</dd></div>
                    <div><dt className="text-slate-500">Pages</dt><dd className="mt-1 font-semibold text-slate-900">{doc.page_count ?? "Unknown"}</dd></div>
                  </dl>
                  <Link to={`/chat?document_id=${encodeURIComponent(doc.document_id)}`} className="mt-4 flex items-center justify-between gap-2 border-t border-slate-100 pt-3 text-sm font-semibold text-blue-700 hover:text-blue-900">Chat with document <ArrowRight size={17} aria-hidden="true" /></Link>
                </article>
              ))}
            </div>
            {!visible.length && (
              <div className="rounded-xl bg-slate-50 p-7 text-center">
                <p className="text-sm text-slate-600">{indexed.length ? "No indexed sources match these filters." : "No indexed knowledge sources yet."}</p>
                {!indexed.length && <Link to="/documents" className="mt-3 inline-flex items-center gap-1.5 text-sm font-semibold text-blue-700">Manage documents <ArrowRight size={15} aria-hidden="true" /></Link>}
              </div>
            )}
          </section>
          <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-200 bg-white p-4 text-sm text-slate-600">
            <span>{documents.length - indexed.length} of {documents.length} registered documents are not indexed.</span>
            <Link to="/documents" className="inline-flex items-center gap-1.5 font-semibold text-blue-700">Manage documents <ArrowRight size={15} aria-hidden="true" /></Link>
          </div>
        </>
      )}
    </div>
  );
}
