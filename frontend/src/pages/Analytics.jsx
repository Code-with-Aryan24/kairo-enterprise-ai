import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  RefreshCw, Database, Layers, MessageSquare, HardDrive, ArrowUpRight,
  AlertCircle, BarChart3, Activity, Timer, ShieldCheck, Cpu,
} from "lucide-react";
import { getAnalyticsSummary } from "../services/api";
import { getWorkspaceOverview } from "../services/workspace";
import PageHeader from "../components/common/PageHeader";

const panel = "min-w-0 rounded-2xl border border-slate-200 bg-white p-5 sm:p-6";
const colors = {
  grounded_answer: "bg-emerald-500",
  insufficient_evidence: "bg-amber-500",
  no_context: "bg-amber-400",
  generation_unavailable: "bg-red-400",
  generation_incomplete: "bg-orange-400",
  request_rejected: "bg-slate-400",
  error: "bg-red-600",
  partial_enterprise_answer: "bg-amber-500",
  business_unavailable: "bg-red-400",
  completed: "bg-slate-500",
};
const labels = {
  grounded_answer: "Grounded answer",
  insufficient_evidence: "Insufficient evidence",
  no_context: "No context",
  generation_unavailable: "Generation unavailable",
  generation_incomplete: "Generation incomplete",
  request_rejected: "Request rejected",
  error: "Execution error",
  completed: "Completed (unclassified)",
  partial_enterprise_answer: "Partial enterprise answer",
  business_unavailable: "Business data unavailable",
};
const stageLabels = {
  retrieval: "Retrieval", generation: "Generation",
  citation_validation: "Citation validation", persistence: "Persistence",
  tool_planning: "Tool planning", tool_execution: "Tool execution",
  business_response: "Business response formatting",
  orchestration: "Orchestration", evidence_consolidation: "Evidence consolidation",
};

function number(value) {
  return Number.isFinite(value) ? value.toLocaleString("en-IN") : "N/A";
}
function percentage(value) {
  return Number.isFinite(value) ? `${value.toFixed(2).replace(/\.?0+$/, "")}%` : "N/A";
}
function latency(ms) {
  if (!Number.isFinite(ms)) return "N/A";
  return ms >= 1000 ? `${(ms / 1000).toFixed(2)} s` : ms > 0 && ms < 0.01 ? `${ms.toFixed(3)} ms` : `${ms.toFixed(2)} ms`;
}
function storage(bytes) {
  if (!Number.isFinite(bytes)) return "N/A";
  if (bytes >= 1000000) return `${(bytes / 1000000).toFixed(2)} MB`;
  if (bytes >= 1000) return `${(bytes / 1000).toFixed(1)} KB`;
  return `${bytes} B`;
}
function timestamp(value) {
  if (!value) return "Not configured";
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? "Not available" : date.toLocaleString();
}
function fraction(value, maximum) {
  return Number.isFinite(value) && Number.isFinite(maximum) && maximum > 0
    ? Math.max(0, Math.min(100, value / maximum * 100)) : 0;
}

function MetricCard({ label, value, detail, icon: Icon, accent = "bg-blue-50 text-blue-700" }) {
  return (
    <div className="min-w-0 rounded-xl border border-slate-200 bg-white p-4 sm:p-5">
      <div className="flex items-center justify-between gap-2">
        <p className="text-sm font-medium text-slate-600">{label}</p>
        <span className={`flex h-10 w-10 shrink-0 items-center justify-center rounded-lg ${accent}`}><Icon size={19} aria-hidden="true" /></span>
      </div>
      <p className="mt-3 break-words text-3xl font-semibold tracking-tight tabular-nums text-slate-900">{value}</p>
      <p className="mt-1 text-xs leading-relaxed text-slate-500">{detail}</p>
    </div>
  );
}

function SectionHeading({ id, title, description, icon: Icon }) {
  return (
    <div id={id} className="scroll-mt-32">
      <h2 className="flex items-center gap-2.5 text-lg font-semibold tracking-tight text-slate-900 sm:text-xl"><Icon size={21} className="shrink-0 text-blue-600" aria-hidden="true" />{title}</h2>
      <p className="mt-1 text-sm leading-relaxed text-slate-600">{description}</p>
    </div>
  );
}

function EmptyState({ message, loading = false }) {
  return (
    <div role={loading ? "status" : undefined} className="rounded-xl bg-slate-50 px-4 py-6 text-center">
      <BarChart3 size={24} className="mx-auto mb-2 text-slate-400" aria-hidden="true" />
      <p className="text-sm text-slate-600">{message}</p>
    </div>
  );
}

function Warning({ children }) {
  return <p role="alert" className="flex items-start gap-2 rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900"><AlertCircle size={18} className="shrink-0" aria-hidden="true" /><span>{children}</span></p>;
}

function DistributionBar({ label, value, maximum, display, color = "bg-blue-600", detail }) {
  const width = fraction(value, maximum);
  return (
    <div className="min-w-0">
      <div className="mb-2 flex items-start justify-between gap-3 text-sm">
        <span className="min-w-0 break-words font-medium text-slate-700">{label}</span>
        <span className="shrink-0 text-right text-xs font-medium tabular-nums text-slate-600">{display ?? number(value)}</span>
      </div>
      <div className="h-2.5 overflow-hidden rounded-full bg-slate-100" aria-hidden="true"><div className={`h-full rounded-full ${color}`} style={{ width: `${width}%` }} /></div>
      {detail && <p className="mt-1.5 text-xs text-slate-500">{detail}</p>}
    </div>
  );
}

function StagePanel({ title, stages }) {
  const max = Math.max(0, ...stages.map(([, stage]) => Number.isFinite(stage?.average_ms) ? stage.average_ms : 0));
  return (
    <div className={panel}>
      <h3 className="font-semibold text-slate-900">{title}</h3>
      <p className="mt-1 text-xs leading-relaxed text-slate-500">Average time for executions that measured each stage. Bars are relative to the longest measured stage in this panel.</p>
      <div className="mt-5 space-y-4">
        {stages.length ? stages.map(([key, stage]) => <DistributionBar key={key} label={stageLabels[key] || key.replace(/_/g, " ")} value={stage?.average_ms} maximum={max} display={latency(stage?.average_ms)} detail={`${number(stage?.executions)} measured executions`} />)
          : <EmptyState message="No stage measurements available." />}
      </div>
    </div>
  );
}

function WorkspaceSection({ overview, loading, error }) {
  const m = overview?.metrics;
  const docsAvailable = overview?.availability?.documents === true;
  const sessionsAvailable = overview?.availability?.sessions === true;
  const coverage = docsAvailable && Number.isFinite(m?.indexingCoverage) ? Math.max(0, Math.min(100, m.indexingCoverage)) : null;
  const indexed = [...(overview?.indexedDocuments || [])].sort((a,b) => (Number(b.chunk_count) || 0) - (Number(a.chunk_count) || 0));
  const recent = overview?.recentSessions || [];
  const maxChunks = Math.max(0, ...indexed.map(d => Number(d.chunk_count) || 0));
  const maxMessages = Math.max(0, ...recent.map(s => Number(s.message_count) || 0));
  const unavailable = !docsAvailable || !sessionsAvailable;
  function display(available, value) { return loading ? "…" : available ? value : "N/A"; }

  return (
    <section className="space-y-4" aria-labelledby="workspace-heading" aria-busy={loading}>
      <SectionHeading id="workspace-heading" title="Workspace analytics" description="Current document inventory, indexing coverage and saved conversation activity." icon={Database} />
      {!loading && (error || unavailable) && <Warning>{error || "Some workspace statistics are unavailable. Refresh to retry."}</Warning>}
      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <MetricCard label="Indexing coverage" value={display(docsAvailable, coverage == null ? "N/A" : `${coverage.toFixed(1)}%`)} detail="Share of registered documents indexed" icon={Database} />
        <MetricCard label="Average chunks" value={display(docsAvailable, m?.totalIndexed > 0 ? (m.totalChunks / m.totalIndexed).toFixed(2) : "N/A")} detail="Per indexed document" icon={Layers} accent="bg-violet-50 text-violet-700" />
        <MetricCard label="Saved messages" value={display(sessionsAvailable, number(m?.totalMessages))} detail="User and assistant messages" icon={MessageSquare} accent="bg-teal-50 text-teal-700" />
        <MetricCard label="Document storage" value={display(docsAvailable, storage(m?.totalStorageBytes))} detail="Registered original document sizes" icon={HardDrive} accent="bg-slate-100 text-slate-700" />
      </div>
      <div className="grid items-start gap-4 xl:grid-cols-2">
        <div className={panel}>
          <h3 className="font-semibold text-slate-900">Document indexing distribution</h3>
          {loading || !docsAvailable ? <div className="mt-4"><EmptyState message={loading ? "Loading document statistics…" : "Document statistics unavailable."} loading={loading} /></div>
            : !m?.totalDocuments ? <div className="mt-4"><EmptyState message="No registered documents yet." /></div>
            : <div className="mt-6 flex flex-wrap items-center justify-center gap-7">
              <div className="relative grid h-40 w-40 shrink-0 place-items-center rounded-full" role="img" aria-label={`${number(m.totalIndexed)} indexed; ${number(m.totalUnindexed)} not indexed`}
                style={{ background: `conic-gradient(#2563eb 0% ${coverage ?? 0}%, #e2e8f0 ${coverage ?? 0}% 100%)` }}>
                <div className="grid h-[118px] w-[118px] place-content-center rounded-full bg-white text-center"><p className="text-3xl font-semibold tracking-tight tabular-nums text-slate-900">{number(m.totalDocuments)}</p><p className="text-xs text-slate-500">Documents</p></div>
              </div>
              <dl className="min-w-[145px] flex-1 space-y-3">
                <div className="flex items-center justify-between gap-3 text-sm"><dt className="flex items-center gap-2 text-slate-600"><span className="h-2.5 w-2.5 rounded-full bg-blue-600" aria-hidden="true" />Indexed</dt><dd className="font-semibold">{number(m.totalIndexed)}</dd></div>
                <div className="flex items-center justify-between gap-3 text-sm"><dt className="flex items-center gap-2 text-slate-600"><span className="h-2.5 w-2.5 rounded-full bg-slate-300" aria-hidden="true" />Not indexed</dt><dd className="font-semibold">{number(m.totalUnindexed)}</dd></div>
                <div className="border-t border-slate-100 pt-3"><dt className="text-xs text-slate-500">Coverage</dt><dd className="mt-1 text-xl font-semibold text-blue-700">{coverage == null ? "N/A" : `${coverage.toFixed(1)}%`}</dd></div>
              </dl>
            </div>}
          <Link to="/documents" className="mt-5 inline-flex items-center gap-2 text-sm font-medium text-blue-700 hover:text-blue-900">Manage documents <ArrowUpRight size={15} aria-hidden="true" /></Link>
        </div>
        <div className={panel}>
          <h3 className="font-semibold text-slate-900">Knowledge chunk distribution</h3>
          <p className="mt-1 text-xs text-slate-500">Indexed chunks by document, sorted by count.</p>
          <div className="mt-5 max-h-80 space-y-4 overflow-y-auto">
            {loading || !docsAvailable ? <EmptyState loading={loading} message={loading ? "Loading knowledge distribution…" : "Knowledge distribution unavailable."} /> : !indexed.length ? <EmptyState message="No indexed knowledge sources yet." /> : indexed.map(d =>
              <DistributionBar key={d.document_id} label={d.filename} value={Number(d.chunk_count) || 0} maximum={maxChunks} display={`${number(Number(d.chunk_count) || 0)} chunks`} />)}
          </div>
          <Link to="/knowledge" className="mt-5 inline-flex items-center gap-2 text-sm font-medium text-blue-700 hover:text-blue-900">Explore knowledge <ArrowUpRight size={15} aria-hidden="true" /></Link>
        </div>
      </div>
      <div className={panel}>
        <h3 className="font-semibold text-slate-900">Conversation activity</h3>
        <p className="mt-1 text-xs text-slate-500">Message counts across the five most recently updated conversations.</p>
        {!loading && sessionsAvailable && <div className="mt-4 grid grid-cols-2 gap-3">{[["Saved conversations",m?.totalConversations],["Saved messages",m?.totalMessages]].map(([label,value]) => <div key={label} className="rounded-lg bg-slate-50 p-3"><p className="text-xs text-slate-500">{label}</p><p className="mt-1 text-xl font-semibold tabular-nums text-slate-900">{number(value)}</p></div>)}</div>}
        <div className="mt-5 space-y-4">
          {loading || !sessionsAvailable ? <EmptyState loading={loading} message={loading ? "Loading conversation statistics…" : "Conversation statistics unavailable."} /> : !recent.length ? <EmptyState message="No saved conversations yet." /> : recent.map(s => (
            <div key={s.id} className="flex items-center gap-3">
              <div className="min-w-0 flex-1"><DistributionBar label={s.title} value={Number(s.message_count) || 0} maximum={maxMessages} display={`${number(Number(s.message_count) || 0)} messages`} color="bg-teal-600" /></div>
              <Link to={`/chat?session_id=${encodeURIComponent(s.id)}`} aria-label={`Open ${s.title}`} className="rounded-lg border border-slate-200 p-2 text-slate-500 hover:bg-blue-50 hover:text-blue-700"><ArrowUpRight size={17} aria-hidden="true" /></Link>
            </div>
          ))}
        </div>
      </div>
      {overview?.fetchedAt && !loading && <p className="text-xs text-slate-500">Workspace snapshot: {timestamp(overview.fetchedAt)}</p>}
    </section>
  );
}

function ExecutionSection({ summary }) {
  const stages = Object.entries(summary.stage_metrics || {});
  const outcomes = Object.entries(summary.outcomes || {}).sort((a,b) => b[1] - a[1]);
  const accepted = summary.accepted_claims;
  const generated = summary.generated_claims;
  const rejected = summary.rejected_claims;
  return (
    <section className="space-y-4" aria-labelledby="execution-heading">
      <SectionHeading id="execution-heading" title="AI execution intelligence" description="Measured pipeline behavior, citation validation, and application-level generation API activity." icon={Activity} />
      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <MetricCard label="Recorded executions" value={number(summary.total_executions)} detail={`${number(summary.execution_errors)} errors · ${number(summary.generation_failures)} generation failures`} icon={Activity} />
        <MetricCard label="Average latency" value={latency(summary.average_latency_ms)} detail="Per recorded execution" icon={Timer} accent="bg-violet-50 text-violet-700" />
        <MetricCard label="Claim acceptance" value={percentage(summary.claim_acceptance_rate)} detail={`${number(accepted)} of ${number(generated)} claims passed provenance checks`} icon={ShieldCheck} accent="bg-emerald-50 text-emerald-700" />
        <MetricCard label="API attempts" value={number(summary.api_attempts)} detail={`${number(summary.average_api_attempts)} per execution · ${number(summary.api_retries)} retries`} icon={Cpu} accent="bg-slate-100 text-slate-700" />
      </div>
      <div className="grid items-start gap-4 xl:grid-cols-2">
        <StagePanel title="Pipeline performance" stages={stages} />
        <div className={panel}>
          <h3 className="font-semibold text-slate-900">Execution outcomes</h3>
          <p className="mt-1 text-xs text-slate-500">Outcome distribution, not answer accuracy.</p>
          <div className="mt-5 space-y-4">
            {outcomes.length && summary.total_executions > 0 ? outcomes.map(([key, count]) =>
              <DistributionBar key={key} label={labels[key] || key.replace(/_/g, " ")} value={count} maximum={summary.total_executions} display={`${number(count)} · ${fraction(count, summary.total_executions).toFixed(1)}%`} color={colors[key] || "bg-slate-500"} />)
              : <EmptyState message="No executions recorded in this baseline yet." />}
          </div>
          <div className="mt-5 grid grid-cols-2 gap-3 border-t border-slate-100 pt-4">{[["Retrieval calls",summary.retrieval_calls],["Retrieved chunks",summary.retrieved_chunks]].map(([label,value]) => <div key={label} className="rounded-lg bg-slate-50 p-3 text-xs text-slate-500">{label}<strong className="mt-1 block text-lg font-semibold text-slate-900">{number(value)}</strong></div>)}</div>
        </div>
      </div>
      <div className={panel}>
        <h3 className="font-semibold text-slate-900">Citation provenance</h3>
        <p className="mt-1 text-xs text-slate-500">Generated, accepted and rejected claims. Provenance acceptance does not establish factual correctness.</p>
        <div className="mt-4 grid grid-cols-3 gap-2 sm:gap-3">{[["Generated",generated,"text-slate-900"],["Accepted",accepted,"text-emerald-700"],["Rejected",rejected,"text-amber-800"]].map(([label,value,color]) => <div key={label} className="rounded-lg bg-slate-50 p-3"><p className="text-xs text-slate-500">{label}</p><p className={`mt-1 text-xl font-semibold tabular-nums ${color}`}>{number(value)}</p></div>)}</div>
        {generated > 0 && Number.isFinite(accepted) && Number.isFinite(rejected) && <div role="img" aria-label={`${accepted} claims accepted, ${rejected} rejected, of ${generated} generated`} className="mt-4 flex h-3 overflow-hidden rounded-full bg-slate-100">
          <div className="h-full bg-emerald-500" style={{ width: `${fraction(accepted, generated)}%` }} />
          <div className="h-full bg-amber-500" style={{ width: `${Math.min(fraction(rejected, generated), 100 - fraction(accepted, generated))}%` }} />
        </div>}
      </div>
    </section>
  );
}

function ToolSourcePanel({ sources }) {
  if (!sources) {
    return <EmptyState message="Source-specific tool telemetry is not available from this backend." />;
  }

  return (
    <div className={panel}>
      <h3 className="font-semibold text-slate-900">Enterprise data sources</h3>
      <p className="mt-1 text-xs text-slate-500">Per-tool metrics, recorded from the source classification update onward.</p>
      <div className="mt-4 grid gap-3 lg:grid-cols-2">
        {[
          ["SAP sandbox", "External OData API", sources.sap, "bg-blue-50 text-blue-800"],
          ["Local enterprise database", "SQLite business records", sources.local, "bg-emerald-50 text-emerald-800"],
        ].map(([label, subtitle, values, accent]) => (
          <div key={label} className="min-w-0 rounded-xl border border-slate-200 p-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <p className="font-semibold text-slate-900">{label}</p>
              <span className={`rounded-md px-2 py-1 text-xs font-medium ${accent}`}>{subtitle}</span>
            </div>
            <dl className="mt-4 grid grid-cols-2 gap-3">
              {[
                ["Tool executions", number(values?.tool_calls)],
                ["Success rate", percentage(values?.tool_success_rate)],
                ["Successful", number(values?.successful_tool_calls)],
                ["Failed", number(values?.failed_tool_calls)],
              ].map(([name, value]) => (
                <div key={name} className="rounded-lg bg-slate-50 p-3">
                  <dt className="text-xs text-slate-500">{name}</dt>
                  <dd className="mt-1 text-xl font-semibold tabular-nums">{value}</dd>
                </div>
              ))}
              <div className="col-span-2 rounded-lg bg-slate-50 p-3">
                <dt className="text-xs text-slate-500">Average tool latency</dt>
                <dd className="mt-1 text-xl font-semibold tabular-nums">{latency(values?.average_latency_ms)}</dd>
                <p className="mt-1 text-xs text-slate-500">{number(values?.timed_tool_calls)} measured tool calls</p>
              </div>
            </dl>
          </div>
        ))}
      </div>
      {sources.unclassified_tool_calls > 0 && (
        <p className="mt-4 rounded-lg bg-amber-50 p-3 text-xs text-amber-900">
          {number(sources.unclassified_tool_calls)} historical or unclassified tool calls are included in overall enterprise totals but cannot be attributed to SAP or the local database.
        </p>
      )}
      <p className="mt-3 text-xs text-slate-500">SAP counts represent controlled tool invocations, not individual HTTP requests. Sandbox results are not production business records.</p>
    </div>
  );
}

function EnterpriseSection({ metrics }) {
  const stages = ["tool_planning", "tool_execution", "business_response"].map(key => [key, metrics.stage_metrics?.[key]]);
  return (
    <section className="space-y-4" aria-labelledby="enterprise-heading">
      <SectionHeading id="enterprise-heading" title="Enterprise execution" description="Controlled local and SAP business lookups, and mixed evidence requests." icon={Database} />
      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <MetricCard label="Business requests" value={number(metrics.business_requests)} detail={`${number(metrics.business_only_requests)} business-only · ${number(metrics.mixed_requests)} mixed`} icon={Database} />
        <MetricCard label="Tool success rate" value={percentage(metrics.tool_success_rate)} detail={`${number(metrics.successful_tool_calls)} successful · ${number(metrics.failed_tool_calls)} failed`} icon={ShieldCheck} accent="bg-emerald-50 text-emerald-700" />
        <MetricCard label="Business-only latency" value={latency(metrics.business_only_average_latency_ms)} detail="Average per business-only execution" icon={Timer} accent="bg-violet-50 text-violet-700" />
        <MetricCard label="Mixed latency" value={latency(metrics.mixed_average_latency_ms)} detail="Average per mixed execution" icon={Activity} accent="bg-teal-50 text-teal-700" />
      </div>
      {metrics.business_requests === 0 && <EmptyState message="No enterprise requests recorded in this baseline yet." />}
      <div className="grid items-start gap-4 xl:grid-cols-2">
        <div className={panel}>
          <h3 className="font-semibold text-slate-900">Tool activity and outcomes</h3>
          <dl className="mt-4 grid grid-cols-2 gap-2 sm:grid-cols-3">
            {[
              ["Planned calls", metrics.planned_tool_calls],
              ["Executed calls", metrics.executed_tool_calls],
              ["Rejected requests", metrics.rejected_business_requests],
              ["Partial answers", metrics.partial_enterprise_answers],
              ["Business unavailable", metrics.business_unavailable],
              ["Business-only API attempts", metrics.business_only_api_attempts],
            ].map(([label, value]) => <div key={label} className="min-w-0 rounded-lg bg-slate-50 p-3"><dt className="text-xs leading-5 text-slate-500">{label}</dt><dd className="mt-1 text-xl font-semibold tabular-nums text-slate-900">{number(value)}</dd></div>)}
          </dl>
          {metrics.executed_tool_calls > 0 && <div className="mt-5 space-y-3"><DistributionBar label="Successful tool calls" value={metrics.successful_tool_calls} maximum={metrics.executed_tool_calls} color="bg-emerald-500" /><DistributionBar label="Failed tool calls" value={metrics.failed_tool_calls} maximum={metrics.executed_tool_calls} color="bg-red-400" /></div>}
        </div>
        <StagePanel title="Business pipeline stages" stages={stages} />
      </div>
      <ToolSourcePanel sources={metrics.tool_sources} />
      <p className="text-xs leading-relaxed text-slate-500">Tool success measures execution status, not answer correctness. N/A indicates no available measurement.</p>
    </section>
  );
}

function TraceTable({ traces }) {
  const [outcome, setOutcome] = useState("all");
  const [scope, setScope] = useState("all");
  const outcomes = [...new Set(traces.map(trace => trace.outcome).filter(Boolean))];
  const scopes = [...new Set(traces.map(trace => trace.scope).filter(Boolean))];
  const visible = traces.filter(trace => (outcome === "all" || trace.outcome === outcome) && (scope === "all" || trace.scope === scope));
  return (
    <section className={panel} aria-labelledby="traces-heading">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div><h2 id="traces-heading" className="scroll-mt-32 font-semibold text-slate-900">Recent execution traces</h2><p className="mt-1 text-xs text-slate-500">Latest ten recorded executions returned by the API. No query or answer text is displayed.</p></div>
        <div className="flex flex-wrap gap-2">
          <select aria-label="Filter traces by outcome" value={outcome} onChange={e => setOutcome(e.target.value)} className="max-w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs text-slate-700"><option value="all">All outcomes</option>{outcomes.map(key => <option key={key} value={key}>{labels[key] || key}</option>)}</select>
          <select aria-label="Filter traces by scope" value={scope} onChange={e => setScope(e.target.value)} className="rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs text-slate-700"><option value="all">All scopes</option>{scopes.map(key => <option key={key} value={key}>{key}</option>)}</select>
        </div>
      </div>
      <p className="mt-3 text-xs text-slate-500">{visible.length} of {traces.length} recent traces{(outcome !== "all" || scope !== "all") && <> · <button type="button" className="font-medium text-blue-700 hover:underline" onClick={() => { setOutcome("all"); setScope("all"); }}>Clear filters</button></>}</p>
      <div className="mt-4">
        {!visible.length ? <EmptyState message={traces.length ? "No traces match these filters." : "No execution traces yet."} /> : (
          <div className="overflow-x-auto rounded-lg border border-slate-100">
            <table className="w-full min-w-[680px] text-left text-sm">
              <thead className="bg-slate-50 text-xs text-slate-600"><tr>{["Recorded at","Scope","Outcome","Latency","API attempts","Business tools","SAP tools"].map(item => <th scope="col" key={item} className="px-3 py-3 font-semibold">{item}</th>)}</tr></thead>
              <tbody className="divide-y divide-slate-100">
                {visible.map(t => <tr key={t.trace_id} className="hover:bg-slate-50">
                  <td className="whitespace-nowrap px-3 py-3 text-xs text-slate-600" title={t.trace_id}>{timestamp(t.created_at)}</td>
                  <td className="px-3 py-3 capitalize text-slate-600">{t.scope || "N/A"}</td>
                  <td className="px-3 py-3"><span className="inline-flex items-center gap-2 rounded-md bg-slate-100 px-2 py-1 text-xs font-medium text-slate-700"><span aria-hidden="true" className={`h-2 w-2 shrink-0 rounded-full ${colors[t.outcome] || "bg-slate-500"}`} />{labels[t.outcome] || t.outcome || "Unknown"}</span></td>
                  <td className="whitespace-nowrap px-3 py-3 tabular-nums text-slate-700">{latency(t.total_latency_ms)}</td>
                  <td className="px-3 py-3 tabular-nums text-slate-700">{t.counters ? number(t.counters.api_attempts ?? 0) : "N/A"}</td>
                  <td className="px-3 py-3 tabular-nums text-slate-700">{t.counters?.business_requests ? number(t.counters.executed_tool_calls) : "—"}</td>
                  <td className="px-3 py-3 tabular-nums text-slate-700">{t.counters?.sap_tool_calls != null ? number(t.counters.sap_tool_calls) : t.counters?.local_tool_calls != null && t.counters.local_tool_calls === t.counters.executed_tool_calls ? "0" : "—"}</td>
                </tr>)}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </section>
  );
}

export default function Analytics() {
  const [overview, setOverview] = useState(null);
  const [summary, setSummary] = useState(null);
  const [workspaceLoading, setWorkspaceLoading] = useState(true);
  const [telemetryLoading, setTelemetryLoading] = useState(true);
  const [workspaceError, setWorkspaceError] = useState("");
  const [telemetryError, setTelemetryError] = useState("");
  const [refreshKey, setRefreshKey] = useState(0);

  useEffect(() => {
    let active = true;
    getWorkspaceOverview().then(data => { if (active) { setOverview(data); setWorkspaceError(""); } })
      .catch(() => { if (active) { setOverview(null); setWorkspaceError("Unable to load workspace analytics."); } })
      .finally(() => { if (active) setWorkspaceLoading(false); });
    getAnalyticsSummary().then(data => { if (active) { setSummary(data); setTelemetryError(""); } })
      .catch(() => { if (active) { setSummary(null); setTelemetryError("Execution telemetry unavailable. Refresh to retry."); } })
      .finally(() => { if (active) setTelemetryLoading(false); });
    return () => { active = false; };
  }, [refreshKey]);

  function refreshAnalytics() {
    setWorkspaceLoading(true);
    setTelemetryLoading(true);
    setWorkspaceError("");
    setTelemetryError("");
    setRefreshKey(key => key + 1);
  }

  const loading = workspaceLoading || telemetryLoading;
  return (
    <div className="mx-auto max-w-[1600px] space-y-7 p-4 sm:p-6 lg:p-8">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <PageHeader title="Analytics" description="Monitor workspace activity, AI execution reliability and enterprise business-tool performance." />
        <button type="button" onClick={refreshAnalytics} disabled={loading} className="inline-flex items-center gap-2 rounded-lg border border-slate-200 bg-white px-4 py-2.5 text-sm font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"><RefreshCw size={16} className={loading ? "animate-spin" : ""} aria-hidden="true" />{loading ? "Refreshing…" : "Refresh"}</button>
      </div>

      <nav aria-label="Analytics sections" className="flex flex-wrap gap-2 rounded-xl border border-slate-200 bg-white p-2">
        {[["workspace-heading","Workspace"],["execution-heading","AI execution"],["enterprise-heading","Enterprise tools"],["traces-heading","Recent traces"]].map(([id,label]) => <a key={id} href={`#${id}`} className="rounded-lg px-3 py-2 text-sm font-medium text-slate-700 hover:bg-blue-50 hover:text-blue-800">{label}</a>)}
      </nav>

      <WorkspaceSection overview={overview} loading={workspaceLoading} error={workspaceError} />

      {telemetryLoading || telemetryError || !summary ? (
        <div className="space-y-4">
          <SectionHeading id="execution-heading" title="AI execution intelligence" description="Recorded pipeline and business telemetry." icon={Activity} />
          {telemetryLoading ? <EmptyState loading message="Loading execution telemetry…" /> : <Warning>{telemetryError || "Execution telemetry is unavailable."}</Warning>}
          <SectionHeading id="enterprise-heading" title="Enterprise execution" description="Business tool telemetry requires a successful analytics response." icon={Database} />
          <div id="traces-heading" className="scroll-mt-32"><EmptyState message={telemetryLoading ? "Loading execution traces…" : "Execution traces unavailable."} loading={telemetryLoading} /></div>
        </div>
      ) : (
        <>
          <p className="rounded-lg border border-slate-200 bg-white px-4 py-3 text-xs text-slate-600">Telemetry baseline: <strong className="font-semibold">{timestamp(summary.baseline_start)}</strong> · {number(summary.total_executions)} recorded executions</p>
          <ExecutionSection summary={summary} />
          {summary.enterprise_metrics ? <EnterpriseSection metrics={summary.enterprise_metrics} /> : (
            <section className="space-y-3"><SectionHeading id="enterprise-heading" title="Enterprise execution" description="Controlled business lookups and mixed requests." icon={Database} /><EmptyState message="Enterprise telemetry is not available from the current response." /></section>
          )}
          <div className="scroll-mt-32" key={refreshKey}><TraceTable traces={Array.isArray(summary.recent_traces) ? summary.recent_traces : []} /></div>
        </>
      )}

      <p className="text-xs leading-relaxed text-slate-500">Workspace counts describe current registered data. Execution metrics cover the telemetry baseline; API attempts count application-level SDK calls, and latency excludes telemetry database writes. Answer accuracy and retrieval quality require separate evaluation.</p>
    </div>
  );
}
