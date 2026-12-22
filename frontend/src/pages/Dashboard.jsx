import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  FileText, Brain, MessageSquare, Layers, ArrowRight, RefreshCw,
  Activity, Upload, BarChart3, AlertCircle, CheckCircle2,
  Database, Users, Wallet, Monitor, Clock,
} from "lucide-react";
import { getWorkspaceOverview } from "../services/workspace";
import { getAnalyticsSummary } from "../services/api";

const panel = "min-w-0 rounded-2xl border border-slate-200 bg-white p-5 sm:p-6";

const agents = [
  { name: "HR", description: "Employee records and leave", icon: Users, accent: "bg-blue-50 text-blue-700" },
  { name: "Finance", description: "Expense claims and summaries", icon: Wallet, accent: "bg-emerald-50 text-emerald-700" },
  { name: "IT", description: "Support tickets and IT knowledge", icon: Monitor, accent: "bg-violet-50 text-violet-700" },
  { name: "SAP", description: "Simulated purchase order records", icon: Layers, accent: "bg-amber-50 text-amber-800" },
];

function formatNumber(value) {
  return typeof value === "number" && Number.isFinite(value)
    ? value.toLocaleString("en-IN")
    : "N/A";
}

function formatDuration(value) {
  if (typeof value !== "number" || !Number.isFinite(value)) return "N/A";
  return value >= 1000 ? `${(value / 1000).toFixed(2)} s` : `${value.toFixed(2)} ms`;
}

function formatDate(value) {
  const date = new Date(value);
  return value && !Number.isNaN(date.getTime())
    ? date.toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" })
    : "Date unavailable";
}

function MetricCard({ label, value, detail, icon: Icon, accent }) {
  return (
    <div className="min-w-0 rounded-xl border border-slate-200 bg-white p-4 sm:p-5">
      <div className="flex items-center justify-between gap-2">
        <h2 className="text-sm font-medium text-slate-600">{label}</h2>
        <span className={`flex h-10 w-10 shrink-0 items-center justify-center rounded-lg ${accent}`}>
          <Icon size={19} aria-hidden="true" />
        </span>
      </div>
      <p className="mt-3 break-words text-3xl font-semibold tracking-tight tabular-nums text-slate-900">{value}</p>
      <p className="mt-1 text-xs leading-relaxed text-slate-500">{detail}</p>
    </div>
  );
}

function SectionHeading({ title, action, to }) {
  return (
    <div className="flex flex-wrap items-center justify-between gap-2">
      <h2 className="text-base font-semibold text-slate-900">{title}</h2>
      {action && (
        <Link to={to} className="inline-flex items-center gap-1.5 rounded text-xs font-semibold text-blue-700 hover:text-blue-900">
          {action}<ArrowRight size={14} aria-hidden="true" />
        </Link>
      )}
    </div>
  );
}

function QuickAction({ title, description, icon: Icon, to }) {
  return (
    <Link to={to} className="group flex min-w-0 items-center gap-3 rounded-xl border border-slate-200 bg-white p-4 transition hover:border-blue-300 hover:bg-blue-50/40">
      <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-lg bg-slate-100 text-slate-700 group-hover:text-blue-700">
        <Icon size={19} aria-hidden="true" />
      </span>
      <div className="min-w-0 flex-1">
        <p className="text-sm font-semibold text-slate-900">{title}</p>
        <p className="mt-1 text-xs leading-relaxed text-slate-500">{description}</p>
      </div>
      <ArrowRight size={16} aria-hidden="true" className="shrink-0 text-slate-400 group-hover:text-blue-600" />
    </Link>
  );
}

function EnterpriseSummary({ metrics, loading, unavailable }) {
  const items = [
    { label: "Business requests", value: formatNumber(metrics?.business_requests) },
    { label: "Successful tool calls", value: formatNumber(metrics?.successful_tool_calls) },
    { label: "Avg. business-only latency", value: formatDuration(metrics?.business_only_average_latency_ms) },
  ];
  return (
    <section className={panel} aria-busy={loading}>
      <SectionHeading title="Enterprise execution" action="View analytics" to="/analytics" />
      {loading ? (
        <p role="status" className="mt-5 text-sm text-slate-500">Loading enterprise telemetry…</p>
      ) : unavailable || !metrics ? (
        <p role="status" className="mt-5 rounded-lg bg-amber-50 p-3 text-sm text-amber-900">
          Enterprise telemetry is unavailable. Workspace features remain independently accessible.
        </p>
      ) : (
        <>
          <div className="mt-4 grid gap-4 sm:grid-cols-3">
            {items.map(({ label, value }) => (
              <div key={label} className="min-w-0 rounded-lg bg-slate-50 p-3">
                <p className="text-xs font-medium leading-relaxed text-slate-600">{label}</p>
                <p className="mt-2 break-words text-xl font-semibold tabular-nums text-slate-900">{value}</p>
              </div>
            ))}
          </div>
          {metrics.business_requests === 0 && (
            <p className="mt-3 text-xs text-slate-500">No business requests recorded in this telemetry baseline yet.</p>
          )}
        </>
      )}
    </section>
  );
}

function Dashboard() {
  const [overview, setOverview] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [enterprise, setEnterprise] = useState(null);
  const [enterpriseLoading, setEnterpriseLoading] = useState(true);
  const [enterpriseUnavailable, setEnterpriseUnavailable] = useState(false);
  const [refreshKey, setRefreshKey] = useState(0);

  useEffect(() => {
    let active = true;
    // These calls are independent: a telemetry outage must not block workspace data.
    getWorkspaceOverview()
      .then((data) => {
        if (!active) return;
        setOverview(data);
        setError("");
      })
      .catch(() => {
        if (!active) return;
        setOverview(null);
        setError("Unable to load workspace information. Refresh to retry.");
      })
      .finally(() => { if (active) setLoading(false); });

    getAnalyticsSummary()
      .then((data) => {
        if (!active) return;
        setEnterprise(data?.enterprise_metrics ?? null);
        setEnterpriseUnavailable(!data?.enterprise_metrics);
      })
      .catch(() => {
        if (!active) return;
        setEnterprise(null);
        setEnterpriseUnavailable(true);
      })
      .finally(() => { if (active) setEnterpriseLoading(false); });

    return () => { active = false; };
  }, [refreshKey]);

  function refreshDashboard() {
    setLoading(true);
    setError("");
    setEnterpriseLoading(true);
    setEnterpriseUnavailable(false);
    setRefreshKey((value) => value + 1);
  }

  const metrics = overview?.metrics;
  const availability = overview?.availability;
  const documentsAvailable = availability?.documents === true;
  const sessionsAvailable = availability?.sessions === true;
  const systemAvailable = availability?.system === true;
  const partialFailure = Boolean(availability && Object.values(availability).some((available) => !available));
  const coverage = documentsAvailable
    ? Math.max(0, Math.min(100, Number(metrics?.indexingCoverage) || 0))
    : 0;
  const recentSessions = overview?.recentSessions || [];

  function metricValue(available, value) {
    if (loading && !overview) return "…";
    return available ? formatNumber(value) : "N/A";
  }

  return (
    <div className="mx-auto max-w-[1600px] space-y-6 p-4 sm:p-6 lg:p-8" aria-busy={loading}>
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="min-w-0">
          <h1 className="kairo-page-title">Workspace overview</h1>
          <p className="kairo-page-description mt-2">Monitor your enterprise knowledge and continue AI-powered conversations.</p>
        </div>
        <button type="button" onClick={refreshDashboard} disabled={loading}
          className="inline-flex items-center gap-2 rounded-lg border border-slate-200 bg-white px-4 py-2.5 text-sm font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50">
          <RefreshCw size={16} aria-hidden="true" className={loading || enterpriseLoading ? "animate-spin" : ""} />
          {loading ? "Refreshing…" : "Refresh"}
        </button>
      </div>

      <div className="flex flex-wrap items-center justify-between gap-2 text-xs" role="status">
        <div className={`flex items-center gap-1.5 font-medium ${systemAvailable ? "text-emerald-700" : "text-amber-800"}`}>
          {systemAvailable ? <CheckCircle2 size={15} aria-hidden="true" /> : <AlertCircle size={15} aria-hidden="true" />}
          {loading ? "Checking workspace services…" : systemAvailable ? "Backend connected" : "Backend connectivity unverified"}
          {overview?.system?.version && <span className="ml-2 font-normal text-slate-500">v{overview.system.version}</span>}
        </div>
        {overview?.fetchedAt && (
          <span className="text-slate-500">
            Last updated: {new Date(overview.fetchedAt).toLocaleString()}
          </span>
        )}
      </div>

      {(error || partialFailure) && (
        <div role="alert" className="flex items-start gap-3 rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900">
          <AlertCircle size={19} aria-hidden="true" className="shrink-0" />
          <p>{error || "Some workspace services are unavailable. Available metrics are displayed below. Refresh to retry."}</p>
        </div>
      )}

      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <MetricCard label="Documents" value={metricValue(documentsAvailable, metrics?.totalDocuments)} detail="Registered knowledge documents" icon={FileText} accent="bg-blue-50 text-blue-700" />
        <MetricCard label="Indexed sources" value={metricValue(documentsAvailable, metrics?.totalIndexed)} detail="Available for AI retrieval" icon={Brain} accent="bg-violet-50 text-violet-700" />
        <MetricCard label="Knowledge chunks" value={metricValue(documentsAvailable, metrics?.totalChunks)} detail="Indexed knowledge segments" icon={Layers} accent="bg-teal-50 text-teal-700" />
        <MetricCard label="Conversations" value={metricValue(sessionsAvailable, metrics?.totalConversations)} detail={sessionsAvailable ? `${formatNumber(metrics?.totalMessages)} saved messages` : "Persistent conversation history"} icon={MessageSquare} accent="bg-slate-100 text-slate-700" />
      </div>

      <div className="grid gap-5 xl:grid-cols-[minmax(0,1.15fr)_minmax(0,1fr)]">
        <section className="relative isolate flex min-w-0 flex-col justify-between overflow-hidden rounded-2xl bg-[#0f172a] p-6 text-white sm:p-8">
          <div aria-hidden="true" className="pointer-events-none absolute inset-0 -z-10 bg-linear-to-br from-[#0f172a] via-[#172554] to-[#1e3a8a]" />
          <div aria-hidden="true" className="pointer-events-none absolute -right-20 -top-20 -z-10 h-64 w-64 rounded-full border-[30px] border-white/5" />
          <div>
            <div className="flex items-center gap-2 text-sm text-blue-200">
              <Activity size={17} aria-hidden="true" /> Enterprise intelligence
            </div>
            <h2 className="mt-5 max-w-xl text-2xl font-semibold leading-tight tracking-tight sm:text-3xl">Answers from documents and business data.</h2>
            <p className="mt-3 max-w-md text-sm leading-relaxed text-slate-300">Ask questions across your knowledge base and supported business records, with traceable evidence and execution insights.</p>
          </div>
          <div className="mt-6 flex flex-wrap items-center gap-3">
            <Link to="/chat" className="kairo-primary-action inline-flex items-center gap-2 rounded-lg px-4 py-3 text-sm font-semibold">
              Ask KAIRO <ArrowRight size={17} aria-hidden="true" />
            </Link>
            <Link to="/knowledge" className="inline-flex items-center gap-2 rounded-lg border border-white/25 px-4 py-3 text-sm font-medium text-white hover:bg-white/10">Explore knowledge</Link>
          </div>
        </section>

        <section className={panel}>
          <SectionHeading title="Specialized agents" />
          <ul className="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-2">
            {agents.map(({ name, description, icon: Icon, accent }) => (
              <li key={name} className="flex min-w-0 items-start gap-2.5 rounded-xl border border-slate-100 p-3">
                <span className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-lg ${accent}`}><Icon size={17} aria-hidden="true" /></span>
                <div className="min-w-0">
                  <p className="text-sm font-semibold text-slate-900">{name}</p>
                  <p className="mt-1 text-xs leading-relaxed text-slate-500">{description}</p>
                </div>
              </li>
            ))}
          </ul>
          <p className="mt-4 border-t border-slate-100 pt-3 text-xs leading-relaxed text-slate-500">
            A general agent handles requests outside specialized domains. Business tools use synthetic demo records.
          </p>
        </section>
      </div>

      <div className="grid items-start gap-5 xl:grid-cols-[minmax(0,1fr)_minmax(0,1.2fr)]">
        <div className="min-w-0 space-y-5">
          <section className={panel}>
            <SectionHeading title="Knowledge coverage" action="Explore" to="/knowledge" />
            {documentsAvailable ? (
              <>
                <p className="mt-5 text-4xl font-semibold tracking-tight tabular-nums text-slate-900">{coverage.toFixed(1)}<span className="text-xl">%</span></p>
                <div role="progressbar" aria-label="Knowledge indexing coverage"
                  aria-valuenow={Math.round(coverage)} aria-valuemin={0} aria-valuemax={100}
                  className="mt-4 h-2.5 overflow-hidden rounded-full bg-slate-100">
                  <div className="h-full rounded-full bg-blue-600 transition-all" style={{ width: `${coverage}%` }} />
                </div>
                <div className="mt-4 flex flex-wrap justify-between gap-3 text-sm">
                  <span className="flex items-center gap-2 text-slate-700"><span aria-hidden="true" className="h-2.5 w-2.5 rounded-full bg-blue-600" />{formatNumber(metrics.totalIndexed)} indexed</span>
                  <span className="flex items-center gap-2 text-slate-500"><span aria-hidden="true" className="h-2.5 w-2.5 rounded-full bg-slate-300" />{formatNumber(metrics.totalUnindexed)} not indexed</span>
                </div>
                {metrics.totalDocuments === 0 && <p className="mt-3 text-xs text-slate-500">Upload a document to build your knowledge base.</p>}
              </>
            ) : <p className="mt-5 text-sm text-slate-500">{loading ? "Loading knowledge metrics…" : "Knowledge metrics unavailable."}</p>}
          </section>
          <EnterpriseSummary metrics={enterprise} loading={enterpriseLoading} unavailable={enterpriseUnavailable} />
        </div>

        <section className={panel}>
          <SectionHeading title="Recent conversations" action="Open chat" to="/chat" />
          <div className="mt-3">
            {!sessionsAvailable ? (
              <p className="py-5 text-sm text-slate-500">{loading ? "Loading conversations…" : "Conversation history unavailable."}</p>
            ) : recentSessions.length === 0 ? (
              <div className="rounded-xl bg-slate-50 px-4 py-8 text-center">
                <MessageSquare size={24} aria-hidden="true" className="mx-auto text-slate-400" />
                <p className="mt-3 text-sm font-medium text-slate-700">No saved conversations yet.</p>
                <Link to="/chat" className="mt-3 inline-flex items-center gap-1 text-sm font-semibold text-blue-700">Start a conversation <ArrowRight size={14} aria-hidden="true" /></Link>
              </div>
            ) : (
              <ul className="divide-y divide-slate-100">
                {recentSessions.map((session) => (
                  <li key={session.id}>
                    <Link to={`/chat?session_id=${encodeURIComponent(session.id)}`}
                      className="group flex min-w-0 items-center gap-3 rounded-lg px-2 py-3.5 hover:bg-slate-50">
                      <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-lg bg-slate-100 text-slate-600 group-hover:bg-blue-50 group-hover:text-blue-700">
                        <MessageSquare size={17} aria-hidden="true" />
                      </div>
                      <div className="min-w-0 flex-1">
                        <p className="truncate text-sm font-semibold text-slate-800">{session.title || "Untitled conversation"}</p>
                        <p className="mt-1 flex flex-wrap items-center gap-1 text-xs text-slate-500">
                          {formatNumber(session.message_count)} messages <span aria-hidden="true">·</span>
                          <Clock size={12} aria-hidden="true" />{formatDate(session.updated_at)}
                        </p>
                      </div>
                      <ArrowRight size={16} aria-hidden="true" className="shrink-0 text-slate-400" />
                    </Link>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </section>
      </div>

      <section aria-label="Quick actions">
        <h2 className="mb-3 text-base font-semibold text-slate-900">Quick actions</h2>
        <div className="grid gap-3 md:grid-cols-3">
          <QuickAction title="Upload documents" description="Add to your knowledge base" icon={Upload} to="/documents" />
          <QuickAction title="Explore knowledge" description="Browse indexed sources" icon={Database} to="/knowledge" />
          <QuickAction title="View analytics" description="Review execution and evidence metrics" icon={BarChart3} to="/analytics" />
        </div>
      </section>
    </div>
  );
}

export default Dashboard;
