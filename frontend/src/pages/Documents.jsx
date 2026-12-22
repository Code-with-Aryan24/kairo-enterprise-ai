import { useEffect, useRef, useState } from "react";
import { FileText, Upload, Search, Trash2, RefreshCw, CheckCircle2, Database, Layers, ChevronRight, X, Sparkles, AlertCircle } from "lucide-react";
import PageHeader from "../components/common/PageHeader";
import { getDocuments, getDocument, uploadDocument, deleteDocument, updateDocumentDomains, classifyDocument } from "../services/api";

const DEPARTMENTS = { hr: "HR", finance: "Finance", it: "IT", sap: "SAP" };

function DomainBadges({ domains = [] }) {
  return <div className="flex flex-wrap gap-1">
    {domains.length ? domains.map(domain => <span key={domain} className="rounded-md bg-blue-50 px-2 py-1 text-xs font-medium text-blue-700">{DEPARTMENTS[domain] || domain}</span>) : <span className="text-xs text-slate-500">Unclassified</span>}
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
  const [indexFilter, setIndexFilter] = useState("all");
  const [loaded, setLoaded] = useState(false);
  const [draftDomains, setDraftDomains] = useState([]);
  const [busy, setBusy] = useState("Loading documents...");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [details, setDetails] = useState(null);
  const [pendingDelete, setPendingDelete] = useState(null);
  const dialogRef = useRef(null);
  const detailsRef = useRef(null);
  const detailsId = details?.document_id;

  useEffect(() => {
    if (pendingDelete && dialogRef.current && !dialogRef.current.open) {
      dialogRef.current.showModal();
    }
  }, [pendingDelete]);

  useEffect(() => {
    if (detailsId) detailsRef.current?.scrollIntoView({ block: "nearest" });
  }, [detailsId]);

  useEffect(() => {
    let active = true;
    getDocuments().then(result => {
      if (active) { setDocuments(result.documents || []); setLoaded(true); }
    }).catch(err => {
      if (active) setError(err.message);
    }).finally(() => {
      if (active) setBusy("");
    });
    return () => { active = false; };
  }, []);

  async function refresh() {
    const result = await getDocuments();
    setDocuments(result.documents || []);
    setLoaded(true);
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
    dialogRef.current?.close();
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
  const filtered = documents.filter(d =>
    (d.filename || "").toLowerCase().includes(search.trim().toLowerCase()) &&
    (domainFilter === "all" || (domainFilter === "unclassified" ? !(d.domains || []).length : (d.domains || []).includes(domainFilter))) &&
    (indexFilter === "all" || (indexFilter === "indexed" ? Boolean(d.indexed) : !d.indexed))
  );
  const buttonStyle = "inline-flex items-center justify-center gap-2 rounded-lg border border-slate-200 bg-white px-3 py-2.5 text-sm font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50 disabled:cursor-not-allowed";
  const isDirty = draftDomains.length !== (details?.domains || []).length || draftDomains.some(id => !(details?.domains || []).includes(id));
  const filtersActive = search.trim() || domainFilter !== "all" || indexFilter !== "all";

  return (
    <div className="mx-auto max-w-[1600px] space-y-5 p-4 sm:p-6 lg:p-8">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <PageHeader title="Documents" description="Upload, index and manage your enterprise knowledge documents." />
        <button type="button" disabled={!!busy} className={buttonStyle} onClick={() => run("Refreshing...", refresh)}>
          <RefreshCw size={16} aria-hidden="true" className={busy === "Refreshing..." ? "animate-spin" : ""} /> Refresh
        </button>
      </div>

      <div className="grid gap-3 sm:grid-cols-3">
        {[
          { label: "Registered documents", value: documents.length, Icon: FileText, color: "bg-blue-50 text-blue-700" },
          { label: "Indexed documents", value: indexed.length, Icon: Database, color: "bg-emerald-50 text-emerald-700" },
          { label: "Total indexed chunks", value: chunks, Icon: Layers, color: "bg-violet-50 text-violet-700" },
        ].map(({ label, value, Icon, color }) => (
          <div key={label} className="min-w-0 rounded-xl border border-slate-200 bg-white p-4 sm:p-5">
            <div className="flex items-center justify-between gap-3">
              <p className="text-sm font-medium text-slate-600">{label}</p>
              <span className={`rounded-lg p-2.5 ${color}`}><Icon size={19} aria-hidden="true" /></span>
            </div>
            <p className="mt-3 text-3xl font-semibold tabular-nums tracking-tight text-slate-900">{loaded ? value.toLocaleString("en-IN") : busy ? "…" : "N/A"}</p>
          </div>
        ))}
      </div>

      <section className="flex flex-wrap items-center justify-between gap-4 rounded-2xl border border-blue-100 bg-white p-5 sm:p-6">
        <div className="flex min-w-0 flex-1 items-start gap-3">
          <div className="flex h-12 w-12 shrink-0 items-center justify-center rounded-xl bg-blue-50 text-blue-700"><Upload size={22} aria-hidden="true" /></div>
          <div className="min-w-0">
            <h2 className="text-base font-semibold text-slate-900">Add a knowledge document</h2>
            <p className="mt-1 text-sm leading-relaxed text-slate-600">Upload a PDF to extract and index its text for retrieval.</p>
            <p className="mt-2 text-xs text-slate-500">PDF only · Up to 20 MiB · Extractable text required</p>
          </div>
        </div>
        <label className={`kairo-primary-action inline-flex items-center gap-2 rounded-lg px-4 py-3 text-sm font-semibold focus-within:outline-2 focus-within:outline-offset-2 focus-within:outline-blue-600 ${busy ? "cursor-not-allowed opacity-50" : "cursor-pointer"}`}>
          <Upload size={16} aria-hidden="true" /> Upload PDF
          <input type="file" aria-label="Upload PDF" accept=".pdf,application/pdf" disabled={!!busy} onChange={handleUpload} className="sr-only" />
        </label>
      </section>

      {busy && <p role="status" className="flex items-center gap-2 rounded-lg border border-blue-100 bg-blue-50 p-3 text-sm text-blue-800"><RefreshCw size={16} className="shrink-0 animate-spin" aria-hidden="true" />{busy}</p>}
      {error && <p role="alert" className="flex items-start gap-2 rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-800"><AlertCircle size={17} className="shrink-0" aria-hidden="true" />{error}</p>}
      {notice && <p role="status" className="flex items-start gap-2 rounded-lg border border-emerald-200 bg-emerald-50 p-3 text-sm text-emerald-800"><CheckCircle2 size={17} className="shrink-0" aria-hidden="true" />{notice}</p>}

      <section aria-labelledby="library-heading" className="min-w-0 rounded-2xl border border-slate-200 bg-white p-4 sm:p-5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 id="library-heading" className="text-base font-semibold text-slate-900">Document library</h2>
          {loaded && <span className="text-xs text-slate-500">{filtered.length} of {documents.length} documents</span>}
        </div>
        <div className="mt-4 grid gap-2 sm:grid-cols-2 xl:grid-cols-[minmax(0,1fr)_auto_auto]">
          <label className="flex min-w-0 items-center gap-2 rounded-lg border border-slate-200 bg-slate-50 px-3 py-2.5 sm:col-span-2 xl:col-span-1">
            <Search size={17} className="shrink-0 text-slate-400" aria-hidden="true" />
            <input type="search" aria-label="Search documents" placeholder="Search documents…" value={search} onChange={e => setSearch(e.target.value)} className="w-full min-w-0 bg-transparent text-sm text-slate-800" />
          </label>
          <select aria-label="Filter by department" value={domainFilter} onChange={e => setDomainFilter(e.target.value)} className={buttonStyle}>
            <option value="all">All departments</option><option value="unclassified">Unclassified</option>
            {Object.entries(DEPARTMENTS).map(([id, name]) => <option key={id} value={id}>{name}</option>)}
          </select>
          <select aria-label="Filter by indexing status" value={indexFilter} onChange={e => setIndexFilter(e.target.value)} className={buttonStyle}>
            <option value="all">All indexing states</option><option value="indexed">Indexed</option><option value="not_indexed">Not indexed</option>
          </select>
        </div>
        {filtersActive && <button type="button" onClick={() => { setSearch(""); setDomainFilter("all"); setIndexFilter("all"); }} className="mt-3 text-xs font-medium text-blue-700 hover:underline">Clear filters</button>}
        <div className="mt-4 grid gap-3 md:grid-cols-2 2xl:grid-cols-3">
          {filtered.map(doc => (
            <article key={doc.document_id} className={`flex min-w-0 flex-col rounded-xl border p-4 ${detailsId === doc.document_id ? "border-blue-300 bg-blue-50/30" : "border-slate-200 bg-white"}`}>
              <div className="flex min-w-0 items-start gap-3">
                <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-lg bg-slate-100 text-blue-700"><FileText size={20} aria-hidden="true" /></span>
                <div className="min-w-0 flex-1">
                  <h3 className="break-all text-sm font-semibold text-slate-900">{doc.filename}</h3>
                  <p className="mt-1 text-xs text-slate-500">{formatSize(doc.size_bytes)} · {formatDate(doc.uploaded_at)}</p>
                </div>
                <button type="button" disabled={!!busy} aria-label={`Delete ${doc.filename}`} onClick={() => setPendingDelete(doc)} className="shrink-0 rounded-lg p-2 text-slate-500 hover:bg-red-50 hover:text-red-700 disabled:opacity-50"><Trash2 size={16} aria-hidden="true" /></button>
              </div>
              <div className="mt-4 flex flex-wrap items-center gap-2">
                <span className={`rounded-md px-2 py-1 text-xs font-semibold ${doc.indexed ? "bg-emerald-50 text-emerald-800" : "bg-amber-50 text-amber-800"}`}>{doc.indexed ? "Indexed" : "Not indexed"}</span>
                <DomainBadges domains={doc.domains || []} />
              </div>
              <dl className="mt-4 grid grid-cols-2 gap-2 rounded-lg bg-slate-50 p-3 text-xs">
                <div><dt className="text-slate-500">Pages</dt><dd className="mt-1 font-semibold text-slate-900">{doc.page_count ?? "—"}</dd></div>
                <div><dt className="text-slate-500">Chunks</dt><dd className="mt-1 font-semibold text-slate-900">{doc.chunk_count ?? "—"}</dd></div>
              </dl>
              <button type="button" disabled={!!busy} onClick={() => openDetails(doc.document_id)} className="mt-4 flex items-center justify-between gap-2 border-t border-slate-100 pt-3 text-left text-sm font-semibold text-blue-700 hover:text-blue-900 disabled:opacity-50">Details & classification <ChevronRight size={16} aria-hidden="true" /></button>
            </article>
          ))}
        </div>
        {!filtered.length && !busy && <p className="rounded-xl bg-slate-50 p-8 text-center text-sm text-slate-600">{!loaded ? "Unable to display documents. Try Refresh." : filtersActive ? "No documents match these filters." : "No documents yet. Upload a PDF to get started."}</p>}
      </section>

      {details && <section ref={detailsRef} className="scroll-mt-24 rounded-2xl border border-slate-200 bg-white p-5 sm:p-6">
        <div className="flex min-w-0 items-start justify-between gap-3">
          <div className="min-w-0">
            <h2 className="text-base font-semibold text-slate-900">Document details</h2>
            <p className="mt-1 break-all text-sm text-slate-600">{details.filename}</p>
          </div>
          <button type="button" aria-label="Close document details" disabled={!!busy} className={buttonStyle} onClick={() => setDetails(null)}><X size={16} aria-hidden="true" /> Close</button>
        </div>
        <dl className="mt-5 grid gap-3 rounded-xl bg-slate-50 p-4 text-sm sm:grid-cols-2 lg:grid-cols-3">
          {[["Document ID", details.document_id], ["Status", details.status ?? "Unknown"], ["Indexed", details.indexed ? "Yes" : "No"], ["Pages", details.page_count ?? "Unknown"], ["Chunks", details.chunk_count ?? "Unknown"], ["Size", formatSize(details.size_bytes)], ["Uploaded", formatDate(details.uploaded_at)], ["Embedding model", details.embedding_model ?? "Unknown"]].map(([label,value]) => <div key={label} className="min-w-0"><dt className="text-xs text-slate-500">{label}</dt><dd className="mt-1 break-all font-medium text-slate-800">{value}</dd></div>)}
        </dl>
        <div className="mt-5 grid items-start gap-4 2xl:grid-cols-2">
          <section className="min-w-0 rounded-xl border border-blue-100 bg-blue-50/40 p-4">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <h3 className="flex items-center gap-2 text-sm font-semibold text-slate-900"><Sparkles size={18} className="text-blue-700" aria-hidden="true" /> AI-suggested departments</h3>
              <button type="button" disabled={!!busy || !details.indexed} className={buttonStyle} onClick={generateSuggestions}><RefreshCw size={15} aria-hidden="true" /> {classification?.status === "completed" ? "Refresh suggestions" : "Generate suggestions"}</button>
            </div>
            <p className="mt-2 text-xs leading-relaxed text-slate-600">Experimental classifier scores, not validated confidence. Suggestions affect retrieval only when saved as department tags.</p>
            {!details.indexed ? <p className="mt-3 text-sm text-slate-600">Document must be indexed first.</p> :
              classification?.status === "completed" ? <>
                <p className="mt-3 text-xs text-slate-600">{classification.analysed_chunks ?? "Unknown"} chunks analysed · Threshold {Number.isFinite(classification.threshold) ? `${Math.round(classification.threshold * 100)}%` : "N/A"}</p>
                {suggestions.length ? <div className="mt-3 space-y-3">
                  {suggestions.map(id => {
                    const score = classification.domain_scores?.[id];
                    const percentage = Number.isFinite(score) ? Math.max(0, Math.min(100, score * 100)) : null;
                    return <div key={id} className="rounded-lg border border-blue-100 bg-white p-3">
                      <div className="flex flex-wrap items-center justify-between gap-2 text-sm"><span className="font-semibold text-slate-800">{DEPARTMENTS[id]}</span><span className="text-xs text-slate-600">Score {percentage === null ? "N/A" : `${percentage.toFixed(1)}%`}</span></div>
                      {percentage !== null && <div role="progressbar" aria-label={`${DEPARTMENTS[id]} classifier score`} aria-valuemin={0} aria-valuemax={100} aria-valuenow={Number(percentage.toFixed(1))} className="mt-2 h-2 overflow-hidden rounded-full bg-slate-100"><div className="h-full rounded-full bg-blue-600" style={{width: `${percentage}%`}} /></div>}
                      <p className="mt-2 text-xs text-slate-500">{classification.supporting_chunks?.[id] ?? "Unknown"} supporting chunks</p>
                    </div>;
                  })}
                  <button type="button" disabled={!!busy || !hasNewSuggestions} className={buttonStyle} onClick={() => setDraftDomains(current => [...new Set([...current, ...suggestions])])}>Add suggestions to selection</button>
                  {!hasNewSuggestions && <p className="text-xs text-slate-600">All suggested departments are already selected.</p>}
                </div> : <p className="mt-3 text-sm text-slate-600">No departments reached the suggestion threshold.</p>}
              </> : <p className="mt-3 text-sm text-slate-600">{classification?.status === "unavailable" ? "Classification unavailable. Try generating suggestions again." : "No suggestions generated yet."}</p>}
          </section>
          <section className="min-w-0 rounded-xl border border-slate-200 p-4">
            <fieldset disabled={!!busy}>
              <legend className="text-sm font-semibold text-slate-900">Department classification</legend>
              <p className="mt-2 text-xs leading-relaxed text-slate-600">Select all relevant departments. Leave empty for unclassified knowledge. Tags guide retrieval, not access permissions.</p>
              <div className="mt-4 grid grid-cols-2 gap-2">
                {Object.entries(DEPARTMENTS).map(([id, name]) => <label key={id} className={`flex cursor-pointer items-center gap-2 rounded-lg border px-3 py-3 text-sm ${draftDomains.includes(id) ? "border-blue-300 bg-blue-50 text-blue-900" : "border-slate-200 text-slate-700"}`}>
                  <input type="checkbox" className="accent-blue-600" checked={draftDomains.includes(id)} onChange={e => setDraftDomains(current => e.target.checked ? [...current, id] : current.filter(domain => domain !== id))} />{name}
                </label>)}
              </div>
            </fieldset>
            <p className="mt-3 text-xs text-slate-500">Saved tags: {(details.domains || []).map(id => DEPARTMENTS[id] || id).join(", ") || "Unclassified"}{isDirty ? " · Unsaved changes" : ""}</p>
            <button type="button" disabled={!!busy || !isDirty} onClick={saveDomains} className="kairo-primary-action mt-4 rounded-lg px-4 py-2.5 text-sm font-semibold disabled:opacity-50">Save departments</button>
          </section>
        </div>
      </section>}

      {pendingDelete && <dialog ref={dialogRef} onCancel={event => { event.preventDefault(); dialogRef.current?.close(); setPendingDelete(null); }} aria-labelledby="delete-title" aria-describedby="delete-description" className="fixed inset-0 m-auto w-[calc(100%_-_2rem)] max-w-md rounded-2xl border border-slate-200 bg-white p-6 text-slate-900 shadow-xl backdrop:bg-slate-950/50">
        <h2 id="delete-title" className="text-lg font-semibold">Delete document?</h2>
        <p id="delete-description" className="mt-3 break-words text-sm leading-relaxed text-slate-600">{pendingDelete.filename} and its active indexed knowledge will be removed. This cannot be undone through the application.</p>
        <div className="mt-6 flex justify-end gap-3">
          <button autoFocus type="button" className={buttonStyle} onClick={() => { dialogRef.current?.close(); setPendingDelete(null); }}>Cancel</button>
          <button type="button" onClick={confirmDelete} disabled={!!busy} className="rounded-lg bg-red-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-red-700 disabled:opacity-50">Delete</button>
        </div>
      </dialog>}
    </div>
  );
}
export default Documents;
