import { useEffect, useState } from "react";
import { Database, FileText, Search, ArrowRight } from "lucide-react";
import { Link } from "react-router-dom";
import PageHeader from "../components/common/PageHeader";
import { getDocuments } from "../services/api";

export default function Knowledge() {
  const [documents, setDocuments] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [search, setSearch] = useState("");

  useEffect(() => {
    let active = true;
    getDocuments().then(data => {
      if (active) setDocuments(data.documents);
    }).catch(err => {
      if (active) setError(err.message);
    }).finally(() => {
      if (active) setLoading(false);
    });
    return () => { active = false; };
  }, []);

  const indexed = documents.filter(doc => doc.indexed);
  const chunks = indexed.reduce((sum, doc) => sum + (doc.chunk_count || 0), 0);
  const coverage = documents.length ? Math.round(indexed.length / documents.length * 100) : 0;
  const visible = indexed.filter(doc => doc.filename.toLowerCase().includes(search.trim().toLowerCase()));
  const stats = [
    { label: "Knowledge sources", value: indexed.length, icon: Database },
    { label: "Indexed chunks", value: chunks, icon: FileText },
    { label: "Indexing coverage", value: `${coverage}%`, icon: Search },
  ];

  return (
    <div className="p-4 sm:p-6 lg:p-8">
      <PageHeader title="Knowledge" description="Explore indexed knowledge and choose the sources KAIRO uses." />
      {loading ? <p className="mt-6 text-sm text-slate-500">Loading knowledge sources...</p> : error ? (
        <p className="mt-6 rounded-lg bg-red-50 p-4 text-sm text-red-700">{error}</p>
      ) : (
        <>
          <div className="grid gap-4 sm:grid-cols-3">
            {stats.map(({ label, value, icon: Icon }) => (
              <div key={label} className="flex items-center justify-between rounded-xl border border-slate-200 bg-white p-5">
                <div><p className="text-sm text-slate-500">{label}</p><p className="mt-2 text-2xl font-bold text-slate-900">{value}</p></div>
                <Icon size={22} className="text-blue-600" />
              </div>
            ))}
          </div>
          <div className="mt-6 flex flex-wrap items-center justify-between gap-4 rounded-xl border border-blue-200 bg-blue-50 p-5">
            <div><h2 className="font-semibold text-slate-900">All Enterprise Knowledge</h2><p className="mt-1 text-sm text-slate-600">Search across all {indexed.length} indexed documents.</p></div>
            <Link to="/chat" className="inline-flex items-center gap-2 rounded-lg bg-blue-600 px-4 py-2 text-sm font-medium text-white">Open global chat <ArrowRight size={16} /></Link>
          </div>
          <div className="mt-6 flex flex-wrap items-center justify-between gap-3">
            <h2 className="font-semibold text-slate-900">Available knowledge sources</h2>
            <input aria-label="Search knowledge sources" value={search} onChange={e => setSearch(e.target.value)} placeholder="Search sources..." className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm" />
          </div>
          <div className="mt-4 grid gap-4 sm:grid-cols-2">
            {visible.map(doc => (
              <div key={doc.document_id} className="min-w-0 rounded-xl border border-slate-200 bg-white p-5">
                <div className="flex items-center justify-between"><FileText size={22} className="text-blue-600" /><span className="text-xs font-medium text-emerald-700">Indexed</span></div>
                <h3 className="mt-3 break-all text-sm font-semibold text-slate-900">{doc.filename}</h3>
                <p className="mt-2 text-sm text-slate-500">{doc.chunk_count} searchable chunks | {doc.page_count ?? "Unknown"} pages</p>
                <Link to={`/chat?document_id=${encodeURIComponent(doc.document_id)}`} className="mt-4 flex items-center justify-between border-t border-slate-200 pt-3 text-sm font-medium text-blue-600">Chat with document <ArrowRight size={16} /></Link>
              </div>
            ))}
          </div>
          {!visible.length && <p className="mt-4 text-sm text-slate-500">No matching indexed sources.</p>}
          <div className="mt-6 rounded-xl border border-slate-200 bg-white p-4 text-sm text-slate-600">
            {documents.length - indexed.length} of {documents.length} registered documents are not indexed. <Link to="/documents" className="font-medium text-blue-600">Manage documents</Link>
          </div>
        </>
      )}
    </div>
  );
}
