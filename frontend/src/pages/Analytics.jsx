import { useEffect, useState } from "react";
import { Link } from "react-router-dom";

import {
  RefreshCw,
  Database,
  Layers,
  MessageSquare,
  HardDrive,
  ArrowUpRight,
  AlertCircle,
  BarChart3,
  Activity,
  Timer,
  ShieldCheck,
  Cpu,
} from "lucide-react";

import { getAnalyticsSummary } from "../services/api";
import PageHeader from "../components/common/PageHeader";
import { getWorkspaceOverview } from "../services/workspace";

function MetricCard({ label, value, detail, icon: Icon }) {
  return (
    <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
      <div className="flex items-center justify-between gap-3">
        <p className="text-sm font-medium text-slate-500">
          {label}
        </p>

        <div className="rounded-xl bg-blue-50 p-2.5 text-blue-600">
          <Icon size={19} />
        </div>
      </div>

      <p className="mt-4 text-3xl font-semibold tracking-tight text-slate-900">
        {value}
      </p>

      <p className="mt-2 text-xs text-slate-500">
        {detail}
      </p>
    </div>
  );
}

function EmptyState({ message }) {
  return (
    <div className="rounded-xl bg-slate-50 p-6 text-center">
      <BarChart3
        size={25}
        className="mx-auto mb-3 text-slate-400"
      />

      <p className="text-sm text-slate-500">
        {message}
      </p>
    </div>
  );
}

function DistributionBar({ label, value, maximum, unit }) {
  const percentage =
    maximum > 0 ? (value / maximum) * 100 : 0;

  return (
    <div>
      <div className="mb-2 flex items-center justify-between gap-4">
        <p
          title={label}
          className="min-w-0 truncate text-sm font-medium text-slate-700"
        >
          {label}
        </p>

        <span className="shrink-0 text-xs text-slate-500">
          {value} {unit}
        </span>
      </div>

      <div className="h-3 overflow-hidden rounded-full bg-slate-100">
        <div
          className="h-full rounded-full bg-blue-600 transition-all duration-500"
          style={{ width: `${percentage}%` }}
        />
      </div>
    </div>
  );
}

function formatStorage(bytes) {
  if (bytes >= 1000000) {
    return `${(bytes / 1000000).toFixed(2)} MB`;
  }

  if (bytes >= 1000) {
    return `${(bytes / 1000).toFixed(1)} KB`;
  }

  return `${bytes} B`;
}

function formatLatency(ms) {
  if (!Number.isFinite(ms)) return "N/A";
  return ms >= 1000 ? `${(ms / 1000).toFixed(2)} s` : `${ms.toFixed(2)} ms`;
}

const outcomeLabels = {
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

function EnterpriseExecutionIntelligence({ metrics }) {
  if (!metrics) return null;

  const stages = [
    ["tool_planning", "Tool planning"],
    ["tool_execution", "Tool execution"],
    ["business_response", "Business response formatting"],
  ];

  return (
    <section className="space-y-4" aria-labelledby="enterprise-execution-heading">
      <div>
        <h3 id="enterprise-execution-heading" className="flex items-center gap-2 text-xl font-semibold text-slate-900">
          <Database size={22} className="text-blue-600" /> Enterprise execution intelligence
        </h3>
        <p className="mt-1 text-sm text-slate-500">Controlled business lookups and mixed document/database requests within the same telemetry baseline.</p>
      </div>
      {metrics.business_requests === 0 && (
        <EmptyState message="No enterprise requests recorded in this baseline yet." />
      )}
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <MetricCard label="Business requests" value={metrics.business_requests ?? "N/A"} detail={`${metrics.business_only_requests ?? "N/A"} business-only · ${metrics.mixed_requests ?? "N/A"} mixed`} icon={Database} />
        <MetricCard label="Tool success rate" value={metrics.tool_success_rate == null ? "N/A" : `${metrics.tool_success_rate}%`} detail={`${metrics.successful_tool_calls ?? "N/A"} successful · ${metrics.failed_tool_calls ?? "N/A"} failed`} icon={ShieldCheck} />
        <MetricCard label="Business-only latency" value={formatLatency(metrics.business_only_average_latency_ms)} detail="Average per business-only execution" icon={Timer} />
        <MetricCard label="Mixed latency" value={formatLatency(metrics.mixed_average_latency_ms)} detail="Average per mixed execution" icon={Activity} />
      </div>
      <div className="grid gap-4 xl:grid-cols-2">
        <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
          <h4 className="font-semibold text-slate-900">Tool activity and outcomes</h4>
          <dl className="mt-4 grid grid-cols-2 gap-4 sm:grid-cols-3">
            {[
              ["Planned calls", metrics.planned_tool_calls],
              ["Executed calls", metrics.executed_tool_calls],
              ["Rejected requests", metrics.rejected_business_requests],
              ["Partial answers", metrics.partial_enterprise_answers],
              ["Business unavailable", metrics.business_unavailable],
              ["Business-only API attempts", metrics.business_only_api_attempts],
            ].map(([label, value]) => (
              <div key={label} className="rounded-lg bg-slate-50 p-3">
                <dt className="text-xs text-slate-500">{label}</dt>
                <dd className="mt-1 text-lg font-semibold text-slate-900">{value ?? "N/A"}</dd>
              </div>
            ))}
          </dl>
        </div>
        <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
          <h4 className="font-semibold text-slate-900">Business pipeline stages</h4>
          <div className="mt-4 space-y-4">
            {stages.map(([key, label]) => {
              const stage = metrics.stage_metrics?.[key];
              return (
                <div key={key} className="border-b border-slate-100 pb-3 last:border-0">
                  <div className="flex flex-wrap justify-between gap-2 text-sm">
                    <span className="font-medium text-slate-700">{label}</span>
                    <span className="text-slate-900">{formatLatency(stage?.average_ms)}</span>
                  </div>
                  <p className="mt-1 text-xs text-slate-500">{stage?.executions ?? 0} measured executions</p>
                </div>
              );
            })}
          </div>
        </div>
      </div>
      <p className="text-xs text-slate-500">Tool success measures execution status, not answer correctness. N/A indicates no available measurement.</p>
    </section>
  );
}

function AIExecutionIntelligence({ refreshKey }) {
  const [summary, setSummary] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    getAnalyticsSummary()
      .then((data) => {
        if (active) {
          setSummary(data);
          setError("");
        }
      })
      .catch(() => {
        if (active) {
          setSummary(null);
          setError("AI execution analytics unavailable. Refresh to retry.");
        }
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => { active = false; };
  }, [refreshKey]);

  const stages = Object.entries(summary?.stage_metrics || {});
  const maxStage = Math.max(0, ...stages.map(([, value]) => value.average_ms ?? 0));
  const outcomes = Object.entries(summary?.outcomes || {});
  const stageLabels = {
    retrieval: "Retrieval", generation: "Generation",
    citation_validation: "Citation validation", persistence: "Persistence",
  };

  return (
    <section className="space-y-5" aria-labelledby="ai-execution-heading">
      <div>
        <h2 id="ai-execution-heading" className="flex items-center gap-2 text-xl font-semibold text-slate-900">
          <Activity size={22} className="text-blue-600" /> AI Execution Intelligence
        </h2>
        <p className="mt-1 text-sm text-slate-500">Measured pipeline performance and evidence validation.</p>
      </div>
      {error ? (
        <p role="alert" className="rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-800">{error}</p>
      ) : !summary ? (
        <EmptyState message={loading ? "Loading execution telemetry..." : "Execution telemetry unavailable."} />
      ) : (
        <>
          <p className="text-xs text-slate-500">Baseline since {new Date(summary.baseline_start).toLocaleString()} · {summary.total_executions} recorded executions</p>
          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <MetricCard label="Executions" value={summary.total_executions} detail={`${summary.execution_errors} execution errors · ${summary.generation_failures} generation failures`} icon={Activity} />
            <MetricCard label="Average latency" value={formatLatency(summary.average_latency_ms)} detail="Per recorded execution" icon={Timer} />
            <MetricCard label="Claim acceptance" value={summary.claim_acceptance_rate == null ? "N/A" : `${summary.claim_acceptance_rate}%`} detail={`${summary.accepted_claims} of ${summary.generated_claims} claims passed provenance checks`} icon={ShieldCheck} />
            <MetricCard label="API attempts" value={summary.api_attempts} detail={`${summary.average_api_attempts ?? "N/A"} per execution · ${summary.api_retries} retries`} icon={Cpu} />
          </div>
          <div className="grid gap-6 xl:grid-cols-2">
            <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm sm:p-6">
              <h3 className="font-semibold text-slate-900">Pipeline performance</h3>
              <p className="mt-2 text-sm text-slate-500">Average latency among executions measuring each stage.</p>
              <div className="mt-5 space-y-4">
                {stages.map(([name, value]) => (
                  <div key={name}>
                    <div className="flex flex-wrap justify-between gap-2 text-sm">
                      <span className="font-medium text-slate-700">{stageLabels[name] || name}</span>
                      <span className="text-slate-500">{formatLatency(value.average_ms)}</span>
                    </div>
                    <div className="mt-2 h-2 overflow-hidden rounded-full bg-slate-100">
                      <div className="h-full rounded-full bg-blue-600" style={{ width: `${maxStage > 0 ? (value.average_ms ?? 0) / maxStage * 100 : 0}%` }} />
                    </div>
                    <p className="mt-1 text-xs text-slate-500">{value.executions} measured executions</p>
                  </div>
                ))}
              </div>
            </div>
            <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm sm:p-6">
              <h3 className="font-semibold text-slate-900">Execution outcomes</h3>
              <p className="mt-2 text-sm text-slate-500">Outcome distribution, not answer accuracy.</p>
              {summary.total_executions === 0 ? <EmptyState message="No executions in this baseline yet." /> : (
                <div className="mt-5 space-y-4">
                  {outcomes.map(([name, count]) => (
                    <DistributionBar key={name} label={outcomeLabels[name] || name} value={count} maximum={summary.total_executions} unit="executions" />
                  ))}
                </div>
              )}
              <div className="mt-5 grid grid-cols-2 gap-3 border-t border-slate-100 pt-4 text-sm text-slate-600">
                <div>Retrieval calls <strong className="block text-lg text-slate-900">{summary.retrieval_calls}</strong></div>
                <div>Retrieved chunks <strong className="block text-lg text-slate-900">{summary.retrieved_chunks}</strong></div>
              </div>
            </div>
          </div>
          <EnterpriseExecutionIntelligence metrics={summary.enterprise_metrics} />
          <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm sm:p-6">
            <h3 className="font-semibold text-slate-900">Recent execution traces</h3>
            <p className="mt-2 text-sm text-slate-500">Latest ten recorded executions. No query or answer content is displayed.</p>
            {summary.recent_traces.length === 0 ? <EmptyState message="No execution traces yet." /> : (
              <div className="mt-4 overflow-x-auto">
                <table className="w-full min-w-[620px] text-left text-sm">
                  <thead className="border-b border-slate-200 text-xs text-slate-500">
                    <tr>{["Recorded at", "Scope", "Outcome", "Latency", "API attempts", "Business tools"].map((label) => <th key={label} scope="col" className="px-3 py-3 font-medium">{label}</th>)}</tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {summary.recent_traces.map((trace) => (
                      <tr key={trace.trace_id}>
                        <td className="whitespace-nowrap px-3 py-3 text-slate-600" title={trace.trace_id}>{new Date(trace.created_at).toLocaleString()}</td>
                        <td className="px-3 py-3 capitalize text-slate-600">{trace.scope}</td>
                        <td className="px-3 py-3 font-medium text-slate-700">{outcomeLabels[trace.outcome] || trace.outcome}</td>
                        <td className="whitespace-nowrap px-3 py-3 text-slate-600">{formatLatency(trace.total_latency_ms)}</td>
                        <td className="px-3 py-3 text-slate-600">{trace.counters?.api_attempts ?? 0}</td>
                        <td className="px-3 py-3 text-slate-600">{trace.counters?.business_requests ? (trace.counters.executed_tool_calls ?? "N/A") : "-"}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
          <p className="text-xs leading-relaxed text-slate-500">Claim acceptance measures citation provenance, not semantic correctness. API attempts count application-level SDK calls. Latency excludes telemetry database writes.</p>
        </>
      )}
    </section>
  );
}

function Analytics() {
  const [overview, setOverview] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [refreshKey, setRefreshKey] = useState(0);

  useEffect(() => {
    let active = true;

    getWorkspaceOverview()
      .then((data) => {
        if (active) {
          setOverview(data);
          setError("");
        }
      })
      .catch(() => {
        if (active) {
          setError("Unable to load workspace analytics.");
        }
      })
      .finally(() => {
        if (active) {
          setLoading(false);
        }
      });

    return () => {
      active = false;
    };
  }, [refreshKey]);

  function refreshAnalytics() {
    setLoading(true);
    setError("");
    setRefreshKey((value) => value + 1);
  }

  const metrics = overview?.metrics;

  const documentsAvailable =
    overview?.availability?.documents === true;

  const sessionsAvailable =
    overview?.availability?.sessions === true;

  const partialFailure =
    overview &&
    (!documentsAvailable || !sessionsAvailable);

  const indexedDocuments = [
    ...(overview?.indexedDocuments || []),
  ].sort(
    (a, b) =>
      (Number(b.chunk_count) || 0) -
      (Number(a.chunk_count) || 0)
  );

  const maximumChunks = Math.max(
    0,
    ...indexedDocuments.map(
      (document) => Number(document.chunk_count) || 0
    )
  );

  const recentSessions = overview?.recentSessions || [];

  const maximumMessages = Math.max(
    0,
    ...recentSessions.map(
      (session) => Number(session.message_count) || 0
    )
  );

  const coverage = documentsAvailable
    ? metrics.indexingCoverage
    : 0;

  const averageChunks =
    documentsAvailable && metrics.totalIndexed > 0
      ? (
          metrics.totalChunks / metrics.totalIndexed
        ).toFixed(2)
      : "N/A";

  const circumference = 2 * Math.PI * 52;

  function displayMetric(available, value) {
    if (loading && !overview) return "...";
    return available ? value : "N/A";
  }

  return (
    <div className="mx-auto max-w-[1600px] space-y-6 p-4 sm:p-6 lg:p-8">

      {/* Heading */}
      <div className="flex flex-wrap items-start justify-between gap-4">
        <PageHeader
          title="Workspace Analytics"
          description="Monitor knowledge, conversation activity and AI execution performance."
        />

        <button
          type="button"
          onClick={refreshAnalytics}
          disabled={loading}
          className="inline-flex items-center gap-2 rounded-lg border border-slate-200 bg-white px-4 py-2 text-sm font-medium text-slate-600 hover:bg-slate-50 disabled:opacity-50"
        >
          <RefreshCw
            size={16}
            className={loading ? "animate-spin" : ""}
          />
          Refresh
        </button>
      </div>

      {/* Availability */}
      {(error || partialFailure) && (
        <div
          role="alert"
          className="flex items-start gap-3 rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-800"
        >
          <AlertCircle size={19} className="shrink-0" />

          <p>
            {error ||
              "Some analytics data is unavailable. Refresh to retry."}
          </p>
        </div>
      )}

      {/* Metrics */}
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <MetricCard
          label="Indexing coverage"
          value={displayMetric(
            documentsAvailable,
            `${coverage.toFixed(1)}%`
          )}
          detail="Documents available for retrieval"
          icon={Database}
        />

        <MetricCard
          label="Average chunks"
          value={displayMetric(
            documentsAvailable,
            averageChunks
          )}
          detail="Per indexed document"
          icon={Layers}
        />

        <MetricCard
          label="Saved messages"
          value={displayMetric(
            sessionsAvailable,
            metrics?.totalMessages
          )}
          detail="User and assistant messages"
          icon={MessageSquare}
        />

        <MetricCard
          label="Document storage"
          value={displayMetric(
            documentsAvailable,
            formatStorage(
              metrics?.totalStorageBytes || 0
            )
          )}
          detail="Registered original document sizes"
          icon={HardDrive}
        />
      </div>

      {/* Knowledge analytics */}
      <div className="grid gap-6 xl:grid-cols-2">

        {/* Indexing distribution */}
        <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm sm:p-6">
          <h2 className="font-semibold text-slate-900">
            Document indexing distribution
          </h2>

          <p className="mt-2 text-sm text-slate-500">
            Current knowledge availability across registered documents.
          </p>

          <div className="mt-6">
            {!documentsAvailable ? (
              <EmptyState
                message={
                  loading
                    ? "Loading document statistics..."
                    : "Document statistics unavailable."
                }
              />
            ) : metrics.totalDocuments === 0 ? (
              <EmptyState message="No registered documents yet." />
            ) : (
              <div className="flex flex-wrap items-center justify-center gap-8">

                {/* SVG donut chart */}
                <svg
                  viewBox="0 0 140 140"
                  className="h-44 w-44 shrink-0"
                  role="img"
                  aria-label={`${metrics.totalIndexed} indexed and ${metrics.totalUnindexed} not indexed documents`}
                >
                  <circle
                    cx="70"
                    cy="70"
                    r="52"
                    fill="none"
                    stroke="#E2E8F0"
                    strokeWidth="18"
                  />

                  <circle
                    cx="70"
                    cy="70"
                    r="52"
                    fill="none"
                    stroke="#2563EB"
                    strokeWidth="18"
                    strokeDasharray={`${(coverage / 100) * circumference} ${circumference}`}
                    transform="rotate(-90 70 70)"
                  />

                  <text
                    x="70"
                    y="69"
                    textAnchor="middle"
                    fontSize="28"
                    fontWeight="600"
                    fill="#0F172A"
                  >
                    {metrics.totalDocuments}
                  </text>

                  <text
                    x="70"
                    y="86"
                    textAnchor="middle"
                    fontSize="10"
                    fill="#64748B"
                  >
                    Documents
                  </text>
                </svg>

                <div className="min-w-[150px] flex-1 space-y-4">
                  <div className="flex items-center gap-3">
                    <span className="h-3 w-3 rounded-sm bg-blue-600" />

                    <span className="flex-1 text-sm text-slate-600">
                      Indexed
                    </span>

                    <span className="font-semibold text-slate-900">
                      {metrics.totalIndexed}
                    </span>
                  </div>

                  <div className="flex items-center gap-3">
                    <span className="h-3 w-3 rounded-sm bg-slate-200" />

                    <span className="flex-1 text-sm text-slate-600">
                      Not indexed
                    </span>

                    <span className="font-semibold text-slate-900">
                      {metrics.totalUnindexed}
                    </span>
                  </div>

                  <div className="border-t border-slate-100 pt-3">
                    <p className="text-xs text-slate-500">
                      Indexing coverage
                    </p>

                    <p className="mt-1 text-xl font-semibold text-blue-600">
                      {coverage.toFixed(1)}%
                    </p>
                  </div>
                </div>
              </div>
            )}
          </div>

          <Link
            to="/documents"
            className="mt-6 inline-flex items-center gap-2 text-sm font-medium text-blue-600 hover:text-blue-800"
          >
            Manage documents
            <ArrowUpRight size={15} />
          </Link>
        </section>

        {/* Chunk distribution */}
        <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm sm:p-6">
          <h2 className="font-semibold text-slate-900">
            Knowledge chunk distribution
          </h2>

          <p className="mt-2 text-sm text-slate-500">
            Indexed knowledge segments contributed by each document.
          </p>

          <div className="mt-6 max-h-80 space-y-5 overflow-y-auto">
            {!documentsAvailable ? (
              <EmptyState
                message={
                  loading
                    ? "Loading knowledge distribution..."
                    : "Knowledge distribution unavailable."
                }
              />
            ) : indexedDocuments.length === 0 ? (
              <EmptyState message="No indexed knowledge sources yet." />
            ) : (
              indexedDocuments.map((document) => (
                <DistributionBar
                  key={document.document_id}
                  label={document.filename}
                  value={Number(document.chunk_count) || 0}
                  maximum={maximumChunks}
                  unit="chunks"
                />
              ))
            )}
          </div>

          <Link
            to="/knowledge"
            className="mt-6 inline-flex items-center gap-2 text-sm font-medium text-blue-600 hover:text-blue-800"
          >
            Explore knowledge
            <ArrowUpRight size={15} />
          </Link>
        </section>
      </div>

      {/* Conversation analytics */}
      <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm sm:p-6">
        <h2 className="font-semibold text-slate-900">
          Conversation activity
        </h2>

        <p className="mt-2 text-sm text-slate-500">
          Saved message distribution across your five most recently updated conversations.
        </p>

        {sessionsAvailable && (
          <div className="mt-5 grid gap-4 sm:grid-cols-2">
            <div className="rounded-xl bg-slate-50 p-4">
              <p className="text-xs text-slate-500">
                Total saved conversations
              </p>

              <p className="mt-2 text-2xl font-semibold text-slate-900">
                {metrics.totalConversations}
              </p>
            </div>

            <div className="rounded-xl bg-slate-50 p-4">
              <p className="text-xs text-slate-500">
                Total saved messages
              </p>

              <p className="mt-2 text-2xl font-semibold text-slate-900">
                {metrics.totalMessages}
              </p>
            </div>
          </div>
        )}

        <div className="mt-6 space-y-5">
          {!sessionsAvailable ? (
            <EmptyState
              message={
                loading
                  ? "Loading conversation statistics..."
                  : "Conversation statistics unavailable."
              }
            />
          ) : recentSessions.length === 0 ? (
            <EmptyState message="No saved conversations yet." />
          ) : (
            recentSessions.map((session) => (
              <div
                key={session.id}
                className="flex items-center gap-4"
              >
                <div className="min-w-0 flex-1">
                  <DistributionBar
                    label={session.title}
                    value={Number(session.message_count) || 0}
                    maximum={maximumMessages}
                    unit="messages"
                  />
                </div>

                <Link
                  to={`/chat?session_id=${encodeURIComponent(
                    session.id
                  )}`}
                  aria-label={`Open ${session.title}`}
                  title="Open conversation"
                  className="shrink-0 rounded-lg border border-slate-200 p-2 text-slate-500 hover:bg-blue-50 hover:text-blue-600"
                >
                  <ArrowUpRight size={17} />
                </Link>
              </div>
            ))
          )}
        </div>
      </section>

      <AIExecutionIntelligence key={refreshKey} refreshKey={refreshKey} />

      {/* Analytics scope */}
      <section className="rounded-xl border border-slate-200 bg-slate-50 p-4">
        <div className="flex items-start gap-3">
          <BarChart3
            size={20}
            className="shrink-0 text-blue-600"
          />

          <div>
            <p className="text-sm font-medium text-slate-800">
              Analytics scope
            </p>

            <p className="mt-1 text-xs leading-relaxed text-slate-500">
              These statistics reflect currently registered
              documents and saved conversations. AI execution metrics
              reflect recorded requests since the telemetry baseline.
              Retrieval quality and answer accuracy require separate evaluation.
            </p>
          </div>
        </div>
      </section>

      {overview?.fetchedAt && (
        <p className="text-right text-xs text-slate-400">
          Last updated:{" "}
          {new Date(overview.fetchedAt).toLocaleString()}
        </p>
      )}
    </div>
  );
}

export default Analytics;
