import { Activity, ChevronDown } from "lucide-react";

const names = {
  hr: "HR",
  finance: "Finance",
  it: "IT",
  sap: "SAP",
  general: "General",
};

const decisionLabels = {
  agreement: "Keyword and ML agreement",
  ml: "ML-based semantic routing",
  keyword: "Keyword-based routing",
  combined: "Combined keyword and ML routing",
  domain_limit: "General routing - domain limit exceeded",
  keyword_fallback: "Keyword fallback - ML unavailable",
};

const strategyLabels = {
  hybrid: "Hybrid routing",
  weighted_keyword: "Weighted keyword routing",
  document_scope: "Explicit document scope",
  business_tool_planning: "Controlled business tool planning",
};

function AgentBadges({ agents = [] }) {
  return (
    <div className="mt-2 flex flex-wrap gap-1.5">
      {agents.length ? (
        agents.map((id) => (
          <span
            key={id}
            className="rounded-md bg-blue-50 px-2 py-1 font-medium text-blue-700"
          >
            {names[id] || id} Agent
          </span>
        ))
      ) : (
        <span className="text-slate-500">
          Not available
        </span>
      )}
    </div>
  );
}

function HybridRoutingInsights({ info }) {
  const probabilities = info.ml_probabilities || {};
  const threshold = info.ml_threshold;

  const hasScores = Object.values(probabilities).some(
    (score) => Number.isFinite(score)
  );

  return (
    <section className="mt-4 rounded-lg border border-slate-200 bg-slate-50 p-3">

      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="font-semibold text-slate-900">
          Hybrid routing analysis
        </h3>

        <span className="rounded-md bg-blue-100 px-2 py-1 font-medium text-blue-700">
          Keyword + ML
        </span>
      </div>

      {/* Independent routing decisions */}
      <div className="mt-3 grid gap-2 sm:grid-cols-2">

        <div className="rounded-lg border border-slate-200 bg-white p-3">
          <p className="font-medium text-slate-600">
            Keyword-based selection
          </p>

          <AgentBadges agents={info.keyword_agents || []} />
        </div>

        <div className="rounded-lg border border-slate-200 bg-white p-3">
          <p className="font-medium text-slate-600">
            ML-based selection
          </p>

          <AgentBadges agents={info.ml_agents || []} />
        </div>

      </div>

      {/* Semantic classification scores */}
      {hasScores && (
        <div className="mt-4">

          <div className="flex flex-wrap items-center justify-between gap-2">
            <h4 className="font-semibold text-slate-800">
              Semantic classification scores
            </h4>

            {Number.isFinite(threshold) && (
              <span className="text-slate-500">
                Threshold: {(threshold * 100).toFixed(0)}%
              </span>
            )}
          </div>

          <div className="mt-3 space-y-3">
            {["hr", "finance", "it", "sap"].map((domain) => {
              const score = probabilities[domain];

              if (!Number.isFinite(score)) return null;

              const percentage = Math.max(
                0,
                Math.min(100, score * 100)
              );

              const selected =
                Number.isFinite(threshold) &&
                score >= threshold;

              return (
                <div key={domain}>

                  <div className="mb-1 flex items-center justify-between gap-2">
                    <span className="font-medium text-slate-700">
                      {names[domain]}
                    </span>

                    <span className="text-slate-600">
                      {percentage.toFixed(1)}%
                    </span>
                  </div>

                  <div
                    role="progressbar"
                    aria-label={`${names[domain]} semantic score`}
                    aria-valuemin={0}
                    aria-valuemax={100}
                    aria-valuenow={Number(percentage.toFixed(1))}
                    className="relative h-2 overflow-hidden rounded-full bg-slate-200"
                  >

                    <div
                      className={`h-full rounded-full ${
                        selected
                          ? "bg-blue-600"
                          : "bg-slate-400"
                      }`}
                      style={{
                        width: `${percentage}%`,
                      }}
                    />

                    {Number.isFinite(threshold) && (
                      <div
                        className="absolute inset-y-0 w-px bg-slate-700"
                        style={{
                          left: `${threshold * 100}%`,
                        }}
                      />
                    )}

                  </div>

                </div>
              );
            })}
          </div>

          <p className="mt-3 leading-5 text-slate-500">
            Scores above or equal to the threshold are
            eligible for ML selection. Final routing also
            considers keyword evidence and agent limits.
            Scores are not calibrated confidence estimates.
          </p>

        </div>
      )}

      {/* Final routing decision */}
      <div className="mt-4 border-t border-slate-200 pt-3">

        <p className="font-semibold text-slate-900">
          Final routing decision
        </p>

        <AgentBadges agents={info.selected_agents || []} />

        <p className="mt-2 font-medium text-blue-700">
          {decisionLabels[info.decision_source] ||
            info.decision_source ||
            "Decision source unavailable"}
        </p>

        {info.reason && (
          <p className="mt-1 leading-5 text-slate-600">
            {info.reason}
          </p>
        )}

        {info.routing_fallback_used && (
          <div className="mt-3 rounded-md border border-amber-200 bg-amber-50 p-2 text-amber-800">
            ML routing was unavailable. KAIRO continued
            using deterministic keyword routing.
          </div>
        )}

      </div>

    </section>
  );
}

const enterpriseLabels = {
  business: "Business data",
  business_only: "Business data",
  mixed: "Business data + document RAG",
  clarification: "Clarification required",
  unsupported: "Unsupported business request",
};

function ToolInsights({ tools }) {
  if (!tools.length) return null;
  return (
    <section className="mt-4">
      <h3 className="font-semibold text-slate-800">Business tool execution</h3>
      <div className="mt-2 space-y-2">
        {tools.map((tool, index) => (
          <div key={index} className="min-w-0 rounded-lg border border-slate-200 bg-white p-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <p className="min-w-0 break-all font-semibold text-slate-800">{tool.tool_name || "Business tool"}</p>
              <span className={`rounded-md px-2 py-1 font-medium ${tool.status === "success" ? "bg-emerald-50 text-emerald-700" : "bg-amber-50 text-amber-800"}`}>
                {(tool.status || "unknown").replace(/_/g, " ")}
              </span>
            </div>
            {(tool.source_system === "sap_sandbox"
              || ["get_sap_business_partner", "list_sap_business_partners"].includes(tool.tool_name)) && (
              <p className="mt-2 inline-flex rounded-md bg-blue-50 px-2 py-1 font-medium text-blue-800">
                SAP sandbox · OData V2
              </p>
            )}
            {tool.agent_id && <p className="mt-1">{names[tool.agent_id] || tool.agent_id} Agent</p>}
            {Number.isFinite(tool.execution_time_ms) && (
              <p className="mt-1 text-slate-500">Execution: {tool.execution_time_ms.toFixed(2)} ms</p>
            )}
            {tool.parameters && Object.keys(tool.parameters).length > 0 && (
              <dl className="mt-2 space-y-1 text-slate-600">
                {Object.entries(tool.parameters).map(([key, value]) => (
                  <div key={key} className="break-words">
                    <dt className="inline font-medium">{key}: </dt>
                    <dd className="inline">{typeof value === "object" ? JSON.stringify(value) : String(value)}</dd>
                  </div>
                ))}
              </dl>
            )}
            {tool.error && <p className="mt-2 break-words text-amber-800">{typeof tool.error === "string" ? tool.error : JSON.stringify(tool.error)}</p>}
          </div>
        ))}
      </div>
    </section>
  );
}

export default function AgentInsights({ data }) {

  if (!data) return null;

  if (data.execution_mode === "standard") {
    return (
      <div className="mt-4 inline-flex items-center gap-2 rounded-md bg-slate-100 px-2.5 py-1.5 text-xs font-medium text-slate-600">
        <Activity size={14} aria-hidden="true" /> Standard RAG execution
      </div>
    );
  }

  const info = data.orchestration;

  if (!info) return null;

  const evidence = info.evidence || {};
  const agents = info.agents || [];
  const tools = Array.isArray(info.tool_results) ? info.tool_results : [];
  const agentIds = [...new Set([
    ...(info.selected_agents || []),
    ...(info.business_agents || []),
    ...(info.document_agents || []),
    ...agents.map((agent) => agent.agent_id),
    ...tools.map((tool) => tool.agent_id),
  ].filter(Boolean))];
  const enterpriseMode = info.enterprise_mode;
  const showDocumentInsights = !enterpriseMode || enterpriseMode === "knowledge"
    || enterpriseMode === "mixed" || agents.length > 0;


  const removed =
    evidence.retrieved_count > 0
      ? Math.round(
          100 *
            (evidence.duplicates_removed || 0) /
            evidence.retrieved_count
        )
      : 0;

  return (
    <details className="group mt-5 min-w-0 rounded-xl border border-slate-200 bg-slate-50/60 text-xs">
      <summary className="flex cursor-pointer list-none items-center gap-3 rounded-xl p-3 [&::-webkit-details-marker]:hidden sm:p-4">
        <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-blue-50 text-blue-700"><Activity size={17} aria-hidden="true" /></span>
        <span className="min-w-0 flex-1">
          <span className="block font-semibold text-slate-800">Execution insights</span>
          <span className="mt-1 block break-words text-slate-600">
            {agentIds.length} agent{agentIds.length === 1 ? "" : "s"}
            {tools.length > 0 && ` · ${tools.length} tool call${tools.length === 1 ? "" : "s"}`}
            {enterpriseMode && ` · ${enterpriseLabels[enterpriseMode] || enterpriseMode}`}
          </span>
        </span>
        <ChevronDown size={16} className="shrink-0 text-slate-500 transition group-open:rotate-180" aria-hidden="true" />
      </summary>
      <div className="min-w-0 border-t border-slate-200 bg-white p-3 sm:p-4">
      {enterpriseMode && (
        <div className="mt-3">
          <span className="rounded-md bg-blue-50 px-2 py-1 font-medium text-blue-700">
            {enterpriseLabels[enterpriseMode] || enterpriseMode}
          </span>
          <AgentBadges agents={agentIds} />
        </div>
      )}

      <p className="mt-3 font-medium text-slate-700">
        {info.reason}
      </p>

      <p className="mt-1 text-slate-500">
        Strategy: {strategyLabels[info.strategy] || info.strategy}
      </p>

      {/* New hybrid routing transparency */}
      {info.strategy === "hybrid" && (
        <HybridRoutingInsights info={info} />
      )}

      {/* Explicit document scope */}
      {info.strategy === "document_scope" && (
        <div className="mt-3 rounded-lg border border-blue-100 bg-blue-50 p-3 text-blue-700">
          Hybrid routing bypassed because a specific
          document was selected. Retrieval remains
          restricted to that document.
        </div>
      )}

      <ToolInsights tools={tools} />

      {showDocumentInsights && (
      <>
      {/* Existing agent execution insights */}
      <h3 className="mt-4 font-semibold text-slate-800">
        Agent execution
      </h3>

      <div className="mt-2 grid gap-2 sm:grid-cols-2">

        {agents.map((agent) => (
          <div
            key={agent.agent_id}
            className="min-w-0 rounded-lg border border-slate-200 bg-white p-3"
          >

            <p className="font-semibold">
              {names[agent.agent_id] || agent.agent_id} Agent
            </p>

            {info.routing_scores?.[agent.agent_id] != null && (
              <p className="mt-1">
                Keyword routing score:{" "}
                {info.routing_scores[agent.agent_id]}
              </p>
            )}

            <p className="mt-1">
              Retrieved chunks: {agent.retrieved_chunks}
            </p>

            <p>
              Eligible documents:{" "}
              {agent.eligible_document_count ??
                "All indexed documents"}
            </p>

            <p
              className={
                agent.fallback_used
                  ? "mt-1 text-amber-700"
                  : "mt-1 text-slate-500"
              }
            >
              {agent.fallback_used
                ? `Fallback: ${
                    agent.fallback_reason ||
                    "Broader retrieval"
                  }`
                : "No fallback required"}
            </p>

          </div>
        ))}

      </div>

      {/* Existing evidence consolidation insights */}
      <h3 className="mt-4 font-semibold text-slate-800">
        Evidence consolidation
      </h3>

      <div className="mt-2 grid grid-cols-2 gap-2 lg:grid-cols-4">

        {[
          ["Retrieved", evidence.retrieved_count],
          ["Unique", evidence.unique_count],
          ["Duplicates removed", evidence.duplicates_removed],
          ["Final context", evidence.final_context_count],
        ].map(([label, value]) => (
          <div
            key={label}
            className="rounded-lg bg-slate-50 p-2"
          >

            <p className="text-slate-500">
              {label}
            </p>

            <p className="mt-1 text-lg font-semibold tabular-nums text-slate-900">
              {value ?? "-"}
            </p>

          </div>
        ))}

      </div>

      <p className="mt-3 text-slate-600">
        {removed}% duplicate entries removed
        {" \u00B7 "}
        Context budget:{" "}
        {evidence.final_context_count ?? "-"}
        /
        {info.context_budget ?? "-"}
      </p>

      <p className="mt-1 leading-5 text-slate-500">
        Keyword routing scores represent weighted keyword
        matches, not confidence probabilities.
        Retrieval fallback and routing fallback are
        independent mechanisms.
      </p>

      </>
      )}
      </div>
    </details>
  );
}
