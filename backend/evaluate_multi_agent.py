"""Run from backend: python evaluate_multi_agent.py"""
import json
import time
import io
from contextlib import redirect_stdout
from pathlib import Path
from statistics import mean
from datetime import datetime, timezone

from app.services.generation_service import generate_rag_answer
from app.services.orchestrator_service import execute_multi_agent
from app.services.telemetry_service import execution_trace, increment_counter

CASES = [
    ('Q1', 'What is the annual paid leave entitlement?', ['hr'], '24 days'),
    ('Q2', 'What is the monthly internet reimbursement limit?', ['finance'], 'INR 1500'),
    ('Q3', 'Which cloud provider is approved?', ['it'], 'Azure'),
    ('Q4', 'How frequently is cybersecurity training required?', ['it'], 'Every 6 months'),
    ('Q5', 'What is the annual leave and internet reimbursement limit?', ['hr', 'finance'], '24 days; INR 1500'),
    ('Q6', 'What is the internet reimbursement limit and approved cloud provider?', ['finance', 'it'], 'INR 1500; Azure'),
    ('Q7', 'Who is the Project Horizon manager?', ['general'], 'Ananya Sharma'),
    ('Q8', 'What is the Project Horizon budget and launch date?', ['finance'], 'INR 72,50,000; 15 March 2027'),
    ('Q9', 'Which technologies were used to build Kairo?', ['general'], 'Review against indexed resume'),
    ('Q10', 'What is the company maternity leave policy?', ['hr'], 'Unsupported candidate: verify corpus before scoring'),
]
FAILURES = {'generation_unavailable', 'generation_incomplete', 'error', 'request_rejected'}
TOP_K = 3


def run_case(case, mode):
    qid, query, expected_agents, reference = case
    row = dict(id=qid, query=query, mode=mode, expected_agents=expected_agents,
               reference=reference, answer=None, sources=[], orchestration=None,
               routing_match=None, manual_correctness=None)
    start = time.perf_counter()
    trace = None
    try:
        with execution_trace(document_scoped=False, top_k=TOP_K) as trace:
            increment_counter('multi_agent_requests' if mode == 'multi_agent' else 'standard_requests')
            with redirect_stdout(io.StringIO()):
                fn = execute_multi_agent if mode == 'multi_agent' else generate_rag_answer
                result = fn(query, top_k=TOP_K)
            row.update(answer=result['answer'], sources=result['sources'], orchestration=result.get('orchestration'))
            if mode == 'multi_agent' and row['orchestration'] is not None:
                row['routing_match'] = set(row['orchestration']['selected_agents']) == set(expected_agents)
    except Exception as exc:
        row['error_type'] = type(exc).__name__
    row['latency_seconds'] = round(time.perf_counter() - start, 3)
    row['outcome'] = trace.outcome if trace else 'error'
    row['counters'] = dict(trace.counters) if trace else {}
    row['timings_ms'] = dict(trace.timings) if trace else {}
    row['source_count'] = len(row['sources'])
    row['status'] = 'SERVICE_FAILURE' if row['outcome'] in FAILURES else 'REVIEW'
    if row.get('error_type'):
        row['status'] = 'ERROR'
    return row


def main():
    rows = []
    path = Path('storage/evaluation') / ('multi_agent_' + datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ') + '.json')
    path.parent.mkdir(parents=True, exist_ok=True)
    for i, case in enumerate(CASES):
        modes = ('standard', 'multi_agent') if i % 2 == 0 else ('multi_agent', 'standard')
        for mode in modes:
            print(f'\n{case[0]} | {mode} | {case[1]}', flush=True)
            row = run_case(case, mode)
            rows.append(row)
            path.write_text(json.dumps({'top_k': TOP_K, 'results': rows}, indent=2, ensure_ascii=False), encoding='utf-8')
            print('Answer:', row['answer'])
            print('Outcome:', row['outcome'], '| Latency:', row['latency_seconds'], '| Sources:', row['source_count'])
            print('Counters:', row['counters'])
            if row['orchestration'] is not None:
                print('Orchestration:', json.dumps(row['orchestration'], ensure_ascii=False))
            time.sleep(2)
    print('\nCOMPARATIVE SUMMARY (correctness requires manual review)')
    paired_ids = {c[0] for c in CASES if sum(r['id'] == c[0] and r['status'] == 'REVIEW' for r in rows) == 2}
    for mode in ('standard', 'multi_agent'):
        group = [r for r in rows if r['mode'] == mode]
        paired = [r for r in group if r['id'] in paired_ids]
        print(mode, '| Runs:', len(group), '| Failures:', sum(r['status'] != 'REVIEW' for r in group), '| Grounded:', sum(r['outcome'] == 'grounded_answer' for r in group))
        print('Paired non-failure runs:', len(paired), '| Mean latency:', round(mean(r['latency_seconds'] for r in paired), 3) if paired else 'N/A')
        for key in ('retrieval_calls', 'api_attempts', 'api_retries', 'duplicate_chunks_removed'):
            print(key, '(all runs):', sum(r['counters'].get(key, 0) for r in group))
        if mode == 'multi_agent':
            assessed = [r for r in group if r['routing_match'] is not None]
            print('Expected routing matches:', sum(r['routing_match'] for r in assessed), '/', len(assessed))
    print('Full results:', path)


if __name__ == '__main__':
    main()
