
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";

import {
  FileText,
  Brain,
  MessageSquare,
  Layers,
  ArrowUpRight,
  ArrowRight,
  RefreshCw,
  Activity,
  Clock,
  Upload,
  BarChart3,
  AlertCircle,
  CheckCircle2,
} from "lucide-react";

import { getWorkspaceOverview } from "../services/workspace";

function MetricCard({ label, value, icon: Icon, detail }) {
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

function QuickAction({ title, description, icon: Icon, to }) {
  return (
    <Link
      to={to}
      className="group flex items-start gap-4 rounded-xl border border-slate-200 bg-white p-4 transition hover:border-blue-300 hover:shadow-sm"
    >
      <div className="rounded-xl bg-slate-100 p-3 text-slate-600 transition group-hover:bg-blue-50 group-hover:text-blue-600">
        <Icon size={20} />
      </div>

      <div className="min-w-0 flex-1">
        <p className="font-medium text-slate-900">
          {title}
        </p>

        <p className="mt-1 text-sm text-slate-500">
          {description}
        </p>
      </div>

      <ArrowUpRight
        size={17}
        className="shrink-0 text-slate-400"
      />
    </Link>
  );
}

function Dashboard() {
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
          setError("Unable to load workspace information.");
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

  function refreshDashboard() {
    setLoading(true);
    setError("");
    setRefreshKey((value) => value + 1);
  }

  const metrics = overview?.metrics;
  const availability = overview?.availability;

  const documentsAvailable =
    availability?.documents === true;

  const sessionsAvailable =
    availability?.sessions === true;

  const systemAvailable =
    availability?.system === true;

  const partialFailure =
    overview &&
    Object.values(availability).some(
      (available) => !available
    );

  function metricValue(available, value) {
    if (loading && !overview) return "...";
    return available ? value : "N/A";
  }

  const coverage = documentsAvailable
    ? metrics.indexingCoverage
    : 0;

  return (
    <div className="mx-auto max-w-[1600px] space-y-6 p-4 sm:p-6 lg:p-8">

      {/* Page heading */}
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <p className="text-xs font-semibold uppercase tracking-[0.18em] text-blue-600">
            Enterprise Workspace
          </p>

          <h1 className="mt-2 text-2xl font-bold tracking-tight text-slate-900 sm:text-3xl">
            Welcome to KAIRO
          </h1>

          <p className="mt-2 text-sm text-slate-500">
            Your knowledge, intelligence and conversations in one place.
          </p>
        </div>

        <button
          type="button"
          onClick={refreshDashboard}
          disabled={loading}
          className="inline-flex items-center gap-2 rounded-lg border border-slate-200 bg-white px-4 py-2 text-sm font-medium text-slate-600 transition hover:bg-slate-50 disabled:opacity-50"
        >
          <RefreshCw
            size={16}
            className={loading ? "animate-spin" : ""}
          />
          Refresh
        </button>
      </div>

      {/* Connectivity */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-200 bg-white px-4 py-3">
        <div className="flex items-center gap-2 text-sm">
          {systemAvailable ? (
            <CheckCircle2
              size={17}
              className="text-emerald-600"
            />
          ) : (
            <AlertCircle
              size={17}
              className="text-amber-500"
            />
          )}

          <span className="font-medium text-slate-700">
            {loading && !overview
              ? "Checking backend connectivity..."
              : systemAvailable
              ? "Backend connected"
              : "Backend connectivity unverified"}
          </span>
        </div>

        <span className="text-xs text-slate-500">
          {overview?.system?.version
            ? `Platform v${overview.system.version}`
            : "KAIRO Enterprise AI"}
        </span>
      </div>

      {/* Error and partial availability */}
      {(error || partialFailure) && (
        <div
          role="alert"
          className="flex items-start gap-3 rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-800"
        >
          <AlertCircle size={19} className="shrink-0" />
          <p>
            {error ||
              "Some workspace services are unavailable. Available metrics are displayed below. Refresh to retry."}
          </p>
        </div>
      )}

      {/* Primary metrics */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <MetricCard
          label="Documents"
          value={metricValue(
            documentsAvailable,
            metrics?.totalDocuments
          )}
          icon={FileText}
          detail="Registered knowledge documents"
        />

        <MetricCard
          label="Indexed sources"
          value={metricValue(
            documentsAvailable,
            metrics?.totalIndexed
          )}
          icon={Brain}
          detail="Available for AI retrieval"
        />

        <MetricCard
          label="Knowledge chunks"
          value={metricValue(
            documentsAvailable,
            metrics?.totalChunks
          )}
          icon={Layers}
          detail="Indexed knowledge segments"
        />

        <MetricCard
          label="Conversations"
          value={metricValue(
            sessionsAvailable,
            metrics?.totalConversations
          )}
          icon={MessageSquare}
          detail={
            sessionsAvailable
              ? `${metrics.totalMessages} saved messages`
              : "Persistent conversation history"
          }
        />
      </div>

      {/* Primary action */}
      <section className="relative overflow-hidden rounded-2xl bg-gradient-to-br from-slate-950 via-slate-900 to-blue-950 p-6 text-white sm:p-8">
        <div
          aria-hidden="true"
          className="pointer-events-none absolute -right-16 -top-24 h-72 w-72 rounded-full bg-blue-500/15 blur-3xl"
        />

        <div className="relative max-w-2xl">
          <div className="mb-4 inline-flex items-center gap-2 rounded-full border border-white/15 bg-white/10 px-3 py-1.5 text-xs text-blue-100">
            <Activity size={14} />
            Evidence-grounded intelligence
          </div>

          <h2 className="text-2xl font-semibold tracking-tight sm:text-3xl">
            Turn enterprise knowledge into intelligence.
          </h2>

          <p className="mt-3 max-w-xl text-sm leading-relaxed text-slate-300">
            Ask questions, explore your documents and receive
            grounded answers with traceable supporting sources.
          </p>

          <Link
            to="/chat"
            className="mt-6 inline-flex items-center gap-2 rounded-lg bg-blue-600 px-5 py-3 text-sm font-medium text-white transition hover:bg-blue-500"
          >
            Start a conversation
            <ArrowRight size={17} />
          </Link>
        </div>
      </section>

      <div className="grid gap-6 xl:grid-cols-2">

        {/* Knowledge coverage */}
        <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
          <div className="flex items-center justify-between gap-3">
            <h2 className="font-semibold text-slate-900">
              Knowledge coverage
            </h2>

            <Brain size={20} className="text-blue-600" />
          </div>

          <p className="mt-2 text-sm text-slate-500">
            Registered documents available for AI retrieval.
          </p>

          {documentsAvailable ? (
            <>
              <p className="mt-6 text-4xl font-semibold tracking-tight text-slate-900">
                {coverage.toFixed(1)}%
              </p>

              <div
                role="progressbar"
                aria-label="Knowledge indexing coverage"
                aria-valuenow={Math.round(coverage)}
                aria-valuemin={0}
                aria-valuemax={100}
                className="mt-4 h-2.5 overflow-hidden rounded-full bg-slate-100"
              >
                <div
                  className="h-full rounded-full bg-blue-600 transition-all duration-500"
                  style={{ width: `${coverage}%` }}
                />
              </div>

              <div className="mt-4 flex flex-wrap justify-between gap-3 text-sm">
                <span className="text-blue-700">
                  {metrics.totalIndexed} indexed
                </span>

                <span className="text-slate-500">
                  {metrics.totalUnindexed} not indexed
                </span>
              </div>
            </>
          ) : (
            <p className="mt-6 text-sm text-slate-500">
              {loading
                ? "Loading knowledge metrics..."
                : "Knowledge metrics unavailable."}
            </p>
          )}

          <Link
            to="/knowledge"
            className="mt-6 inline-flex items-center gap-2 text-sm font-medium text-blue-600 hover:text-blue-800"
          >
            Explore knowledge
            <ArrowRight size={15} />
          </Link>
        </section>

        {/* Recent conversations */}
        <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
          <div className="flex items-center justify-between gap-3">
            <h2 className="font-semibold text-slate-900">
              Recent conversations
            </h2>

            <Clock size={19} className="text-slate-400" />
          </div>

          <p className="mt-2 text-sm text-slate-500">
            Continue where you left off.
          </p>

          <div className="mt-4 space-y-2">
            {!sessionsAvailable ? (
              <p className="py-4 text-sm text-slate-500">
                {loading
                  ? "Loading conversations..."
                  : "Conversation history unavailable."}
              </p>
            ) : overview.recentSessions.length === 0 ? (
              <div className="rounded-xl bg-slate-50 p-5 text-center text-sm text-slate-500">
                No conversations yet. Start a chat to explore
                your enterprise knowledge.
              </div>
            ) : (
              overview.recentSessions.map((session) => (
                <Link
                  key={session.id}
                  to={`/chat?session_id=${encodeURIComponent(
                    session.id
                  )}`}
                  className="flex items-center gap-3 rounded-xl border border-slate-100 p-3 transition hover:border-blue-200 hover:bg-blue-50/50"
                >
                  <MessageSquare
                    size={18}
                    className="shrink-0 text-blue-600"
                  />

                  <div className="min-w-0 flex-1">
                    <p className="truncate text-sm font-medium text-slate-700">
                      {session.title}
                    </p>

                    <p className="mt-1 text-xs text-slate-400">
                      {session.message_count} messages
                      {" · "}
                      {new Date(
                        session.updated_at
                      ).toLocaleDateString()}
                    </p>
                  </div>

                  <ArrowRight
                    size={15}
                    className="shrink-0 text-slate-400"
                  />
                </Link>
              ))
            )}
          </div>

          <Link
            to="/chat"
            className="mt-5 inline-flex items-center gap-2 text-sm font-medium text-blue-600 hover:text-blue-800"
          >
            Open chat workspace
            <ArrowRight size={15} />
          </Link>
        </section>
      </div>

      {/* Quick actions */}
      <section>
        <h2 className="mb-4 text-lg font-semibold text-slate-900">
          Quick actions
        </h2>

        <div className="grid gap-4 md:grid-cols-3">
          <QuickAction
            title="Upload documents"
            description="Expand your enterprise knowledge base."
            icon={Upload}
            to="/documents"
          />

          <QuickAction
            title="Explore knowledge"
            description="Discover indexed information sources."
            icon={Brain}
            to="/knowledge"
          />

          <QuickAction
            title="View analytics"
            description="Understand workspace activity."
            icon={BarChart3}
            to="/analytics"
          />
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

export default Dashboard;
