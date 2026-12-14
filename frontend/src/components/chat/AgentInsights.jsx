const names = { hr: "HR", finance: "Finance", it: "IT", sap: "SAP", general: "General" };

export default function AgentInsights({ data }) {
  if (!data) return null;
  if (data.execution_mode === "standard") {
    return <p className="mt-3 text-xs text-slate-500">Standard RAG execution</p>;
  }
  const info = data.orchestration;
  if (!info) return null;
  const evidence = info.evidence || {};
  const agents = info.agents || [];
  const removed = evidence.retrieved_count > 0
    ? Math.round(100 * evidence.duplicates_removed / evidence.retrieved_count) : 0;
  return (
    <details className="mt-4 rounded-lg border border-slate-200 bg-white p-3 text-xs">
      <summary className="cursor-pointer font-semibold text-blue-700">
        Execution insights · {agents.length} agent{agents.length === 1 ? "" : "s"}
      </summary>
      <p className="mt-3 font-medium text-slate-700">{info.reason}</p>
      <p className="mt-1 text-slate-500">Strategy: {info.strategy}</p>
      <div className="mt-3 grid gap-2 sm:grid-cols-2">
        {agents.map(agent => (
          <div key={agent.agent_id} className="rounded-lg border border-slate-200 p-3">
            <p className="font-semibold">{names[agent.agent_id] || agent.agent_id} Agent</p>
            {info.routing_scores?.[agent.agent_id] != null && <p className="mt-1">Routing score: {info.routing_scores[agent.agent_id]}</p>}
            <p className="mt-1">Retrieved chunks: {agent.retrieved_chunks}</p>
            <p>Eligible documents: {agent.eligible_document_count ?? "All indexed documents"}</p>
            <p className={agent.fallback_used ? "mt-1 text-amber-700" : "mt-1 text-slate-500"}>
              {agent.fallback_used ? `Fallback: ${agent.fallback_reason || "Broader retrieval"}` : "No fallback required"}
            </p>
          </div>
        ))}
      </div>
      <div className="mt-3 grid grid-cols-2 gap-2 sm:grid-cols-4">
        {[["Retrieved", evidence.retrieved_count], ["Unique", evidence.unique_count], ["Duplicates removed", evidence.duplicates_removed], ["Final context", evidence.final_context_count]].map(([label, value]) => (
          <div key={label} className="rounded-lg bg-slate-50 p-2">
            <p className="text-slate-500">{label}</p>
            <p className="mt-1 text-lg font-semibold">{value ?? "—"}</p>
          </div>
        ))}
      </div>
      <p className="mt-3 text-slate-600">{removed}% duplicate entries removed · Context budget: {evidence.final_context_count}/{info.context_budget}</p>
      <p className="mt-1 text-slate-500">Routing scores are keyword weights, not confidence probabilities.</p>
    </details>
  );
}
