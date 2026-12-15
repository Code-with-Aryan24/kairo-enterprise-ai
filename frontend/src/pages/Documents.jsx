import { useEffect, useState } from "react";
import { FileText, Upload, Search, Trash2, RefreshCw } from "lucide-react";
import PageHeader from "../components/common/PageHeader";
import { getDocuments, getDocument, uploadDocument, deleteDocument, updateDocumentDomains, classifyDocument } from "../services/api";

const DEPARTMENTS = { hr: "HR", finance: "Finance", it: "IT", sap: "SAP" };

function DomainBadges({ domains = [] }) {
  return <div className="flex flex-wrap gap-1">
    {domains.length ? domains.map(domain => <span key={domain} className="rounded-full bg-blue-50 px-2 py-1 text-xs font-medium text-blue-700">{DEPARTMENTS[domain] || domain}</span>) : <span className="text-xs text-slate-500">Unclassified</span>}
  </div>;
}

function formatSize(bytes) {
  if (!Number.isFinite(bytes)) return "Unknown";
  return bytes >= 1048576 ? `${(bytes / 1048576).toFixed(1)} MiB` : `${(bytes / 1024).toFixed(1)} KiB`;
}
function formatDate(value) {
  if (!value || Number.isNaN(Date.parse(value))) return "Unknown";
  return new Date(value).toLocaleDateString();
}

function Documents() {
  const [documents, setDocuments] = useState([]);
  const [search, setSearch] = useState("");
  const [domainFilter, setDomainFilter] = useState("all");
  const [draftDomains, setDraftDomains] = useState([]);
  const [busy, setBusy] = useState("Loading documents...");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [details, setDetails] = useState(null);
  const [pendingDelete, setPendingDelete] = useState(null);

  useEffect(() => {
    let active = true;
    getDocuments().then(result => {
      if (active) setDocuments(result.documents);
    }).catch(err => {
      if (active) setError(err.message);
    }).finally(() => {
      if (active) setBusy("");
    });
    return () => { active = false; };
  }, []);

  async function refresh() {
    const result = await getDocuments();
    setDocuments(result.documents);
  }
  async function run(label, operation) {
    setBusy(label);
    setError("");
    setNotice("");
    try { await operation(); }
    catch (err) { setError(err.message || "Operation failed."); }
    finally { setBusy(""); }
  }
  function handleUpload(event) {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file || busy) return;
    run("Uploading and indexing PDF...", async () => {
      if (file.size > 20 * 1024 * 1024) throw new Error("PDF exceeds the 20 MiB upload limit.");
      if (!file.size) throw new Error("Choose a non-empty PDF.");
      const doc = await uploadDocument(file);
      setNotice(`${doc.filename} uploaded successfully.`);
      await refresh();
    });
  }
  function confirmDelete() {
    const doc = pendingDelete;
    if (!doc || busy) return;
    setPendingDelete(null);
    run("Deleting document...", async () => {
      const result = await deleteDocument(doc.document_id);
      setDocuments(current => current.filter(d => d.document_id !== doc.document_id));
      setDetails(current => current?.document_id === doc.document_id ? null : current);
      setNotice(result.cleanup_pending ? "Document removed from active knowledge; temporary file cleanup is pending." : "Document deleted successfully.");
      await refresh();
    });
  }
  function openDetails(id) {
    run("Loading details...", async () => {
      const doc = await getDocument(id);
      setDetails(doc);
      setDraftDomains(doc.domains || []);
    });
  }

  function saveDomains() {
    if (!details || busy) return;
    run("Saving departments...", async () => {
      const updated = await updateDocumentDomains(details.document_id, draftDomains);
      setDetails(updated);
      setDraftDomains(updated.domains || []);
      setDocuments(current => current.map(doc => doc.document_id === updated.document_id ? updated : doc));
      setNotice("Document departments updated successfully.");
    });
  }

  function generateSuggestions() {
    if (!details?.indexed || busy) return;
    run("Generating department suggestions...", async () => {
      const updated = await classifyDocument(details.document_id);
      setDetails(updated);
      setDocuments(current => current.map(doc => doc.document_id === updated.document_id ? updated : doc));
      setNotice("Department suggestions updated. Review before saving.");
    });
  }

  const classification = details?.classification;
  const suggestions = (classification?.suggested_domains || []).filter(id => Object.hasOwn(DEPARTMENTS, id));
  const hasNewSuggestions = suggestions.some(id => !draftDomains.includes(id));

  const indexed = documents.filter(d => d.indexed);
  const chunks = indexed.reduce((sum, d) => sum + (Number(d.chunk_count) || 0), 0);
  const filtered = documents.filter(d => (d.filename || "").toLowerCase().includes(search.trim().toLowerCase()) && (domainFilter === "all" || (domainFilter === "unclassified" ? !(d.domains || []).length : (d.domains || []).includes(domainFilter))));
  const buttonStyle = "inline-flex items-center gap-2 rounded-lg border border-slate-200 px-3 py-2 text-sm font-medium hover:bg-slate-50 disabled:opacity-50 disabled:cursor-not-allowed";

  return (
    <div className="p-4 sm:p-6 lg:p-8">
      <PageHeader title="Documents" description="Manage your enterprise documents and searchable knowledge sources." />
      <div className="grid gap-4 sm:grid-cols-3">
        {[["Registered documents", documents.length], ["Indexed documents", indexed.length], ["Total indexed chunks", chunks]].map(([label, value]) => (
          <div key={label} className="rounded-xl border border-slate-200 bg-white p-5">
            <p className="text-sm text-slate-500">{label}</p><p className="mt-2 text-3xl font-semibold text-slate-900">{value}</p>
          </div>
        ))}
      </div>
      <div className="mt-6 rounded-xl border border-slate-200 bg-white">
        <div className="flex flex-wrap items-center gap-3 border-b border-slate-200 p-4">
          <div className="flex min-w-48 flex-1 items-center gap-2 rounded-lg border border-slate-300 px-3">
            <Search size={18} className="text-slate-400" />
            <input aria-label="Search documents" placeholder="Search documents..." value={search} onChange={e => setSearch(e.target.value)} className="w-full py-2 text-sm outline-none" />
          </div>
          <select aria-label="Filter by department" value={domainFilter} onChange={e => setDomainFilter(e.target.value)} className={buttonStyle}>
            <option value="all">All departments</option>
            <option value="unclassified">Unclassified</option>
            {Object.entries(DEPARTMENTS).map(([id, name]) => <option key={id} value={id}>{name}</option>)}
          </select>
          <button type="button" disabled={!!busy} className={buttonStyle} onClick={() => run("Refreshing...", refresh)}><RefreshCw size={16} /> Refresh</button>
          <label className={`inline-flex items-center gap-2 rounded-lg bg-blue-600 px-4 py-2 text-sm font-medium text-white ${busy ? "opacity-50 cursor-not-allowed" : "cursor-pointer hover:bg-blue-700"}`}>
            <Upload size={16} /> Upload PDF
            <input type="file" accept=".pdf,application/pdf" disabled={!!busy} onChange={handleUpload} className="sr-only" />
          </label>
        </div>
        <div className="space-y-2 px-4 pt-3 text-sm">
          <p className="text-xs text-slate-500">PDF only · Up to 20 MiB · Extractable text required</p>
          {busy && <p role="status" className="rounded-lg bg-blue-50 p-3 text-blue-700">{busy}</p>}
          {error && <p role="alert" className="rounded-lg bg-red-50 p-3 text-red-700">{error}</p>}
          {notice && <p role="status" className="rounded-lg bg-emerald-50 p-3 text-emerald-800">{notice}</p>}
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="text-xs text-slate-500"><tr>{["Document", "Departments", "Status", "Pages", "Chunks", "Size", "Uploaded", "Actions"].map(h => <th key={h} className="px-4 py-3 font-medium">{h}</th>)}</tr></thead>
            <tbody className="divide-y divide-slate-100">
              {filtered.map(doc => <tr key={doc.document_id} className="hover:bg-slate-50">
                <td className="min-w-48 px-4 py-3"><button disabled={!!busy} type="button" onClick={() => openDetails(doc.document_id)} className="flex items-center gap-2 text-left font-medium text-blue-700 hover:underline disabled:opacity-50"><FileText size={17} className="shrink-0" />{doc.filename}</button></td>
                <td className="px-4 py-3"><DomainBadges domains={doc.domains || []} /></td>
                <td className="whitespace-nowrap px-4 py-3"><span className={`rounded-full px-2 py-1 text-xs ${doc.indexed ? "bg-emerald-50 text-emerald-700" : "bg-slate-100 text-slate-600"}`}>{doc.indexed ? "Indexed" : "Not indexed"}</span></td>
                <td className="px-4 py-3">{doc.page_count ?? "—"}</td><td className="px-4 py-3">{doc.chunk_count ?? "—"}</td><td className="whitespace-nowrap px-4 py-3">{formatSize(doc.size_bytes)}</td><td className="whitespace-nowrap px-4 py-3">{formatDate(doc.uploaded_at)}</td>
                <td className="px-4 py-3"><button type="button" disabled={!!busy} aria-label={`Delete ${doc.filename}`} onClick={() => setPendingDelete(doc)} className="rounded-lg p-2 text-red-600 hover:bg-red-50 disabled:opacity-50"><Trash2 size={17} /></button></td>
              </tr>)}
            </tbody>
          </table>
          {!filtered.length && !busy && <p className="p-8 text-center text-sm text-slate-500">{error ? "Unable to display documents. Try Refresh." : (search || domainFilter !== "all") ? "No matching documents." : "No documents yet. Upload a PDF to get started."}</p>}
        </div>
      </div>
      {details && <section className="mt-5 rounded-xl border border-slate-200 bg-white p-5">
        <div className="flex items-center justify-between gap-3"><h2 className="font-semibold text-slate-900">Document details</h2><button type="button" disabled={!!busy} className={buttonStyle} onClick={() => setDetails(null)}>Close</button></div>
        <dl className="mt-4 grid gap-3 text-sm sm:grid-cols-2">{[["Filename", details.filename], ["Document ID", details.document_id], ["Status", details.status], ["Indexed", details.indexed ? "Yes" : "No"], ["Pages", details.page_count ?? "Unknown"], ["Chunks", details.chunk_count ?? "Unknown"], ["Size", formatSize(details.size_bytes)], ["Uploaded", formatDate(details.uploaded_at)], ["Embedding model", details.embedding_model ?? "Unknown"]].map(([label,value]) => <div key={label}><dt className="text-slate-500">{label}</dt><dd className="break-all font-medium text-slate-800">{value}</dd></div>)}</dl>
        <div className="mt-5 border-t border-slate-200 pt-4">
          <div className="mb-5 rounded-lg border border-slate-200 bg-slate-50 p-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h3 className="font-semibold text-slate-900">AI-suggested departments</h3>
              <button type="button" disabled={!!busy || !details.indexed} className={buttonStyle} onClick={generateSuggestions}>
                <RefreshCw size={16} /> {classification?.status === "completed" ? "Refresh suggestions" : "Generate suggestions"}
              </button>
            </div>
            <p className="mt-2 text-xs text-slate-500">Experimental classifier scores, not validated confidence. Suggestions do not affect retrieval until saved as departments.</p>
            {!details.indexed ? <p className="mt-3 text-sm text-slate-500">Document must be indexed first.</p> :
              classification?.status === "completed" ? <>
                <p className="mt-3 text-xs text-slate-500">{classification.analysed_chunks} chunks analysed · Threshold {Math.round(classification.threshold * 100)}%</p>
                {suggestions.length ? <div className="mt-3 space-y-2">
                  {suggestions.map(id => <div key={id} className="flex flex-wrap items-center justify-between gap-2 text-sm">
                    <span className="font-medium text-slate-800">{DEPARTMENTS[id]}</span>
                    <span className="text-slate-600">Score {(classification.domain_scores[id] * 100).toFixed(1)}% · {classification.supporting_chunks[id]} supporting chunks</span>
                  </div>)}
                  <button type="button" disabled={!!busy || !hasNewSuggestions} className={buttonStyle} onClick={() => setDraftDomains(current => [...new Set([...current, ...suggestions])])}>Add suggestions to selection</button>
                  {!hasNewSuggestions && <p className="text-xs text-slate-500">All suggested departments are already selected.</p>}
                </div> : <p className="mt-3 text-sm text-slate-500">No departments reached the suggestion threshold.</p>}
              </> : <p className="mt-3 text-sm text-slate-500">{classification?.status === "unavailable" ? "Classification unavailable. Try generating suggestions again." : "No suggestions generated yet."}</p>}
          </div>
          <fieldset disabled={!!busy}>
            <legend className="font-semibold text-slate-900">Department classification</legend>
            <p className="mt-1 text-sm text-slate-500">Select all relevant departments. Leave empty for unclassified knowledge. Tags guide retrieval, not access permissions.</p>
            <div className="mt-3 flex flex-wrap gap-3">
              {Object.entries(DEPARTMENTS).map(([id, name]) => <label key={id} className="flex items-center gap-2 rounded-lg border border-slate-200 px-3 py-2 text-sm">
                <input type="checkbox" checked={draftDomains.includes(id)} onChange={e => setDraftDomains(current => e.target.checked ? [...current, id] : current.filter(domain => domain !== id))} />{name}
              </label>)}
            </div>
          </fieldset>
          <button type="button" disabled={!!busy || (draftDomains.length === (details.domains || []).length && draftDomains.every(domain => (details.domains || []).includes(domain)))} onClick={saveDomains} className="mt-4 rounded-lg bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-700 disabled:opacity-50">Save departments</button>
        </div>
      </section>}
      {pendingDelete && <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4">
        <section role="alertdialog" aria-modal="true" aria-labelledby="delete-title" className="w-full max-w-md rounded-xl bg-white p-6 shadow-xl">
          <h2 id="delete-title" className="text-lg font-semibold">Delete document?</h2><p className="mt-3 break-words text-sm text-slate-600">{pendingDelete.filename} and its active indexed knowledge will be removed. This cannot be undone through the application.</p>
          <div className="mt-6 flex justify-end gap-3"><button autoFocus type="button" className={buttonStyle} onClick={() => setPendingDelete(null)}>Cancel</button><button type="button" onClick={confirmDelete} disabled={!!busy} className="rounded-lg bg-red-600 px-4 py-2 text-sm font-medium text-white hover:bg-red-700 disabled:opacity-50">Delete</button></div>
        </section>
      </div>}
    </div>
  );
}
export default Documents;
