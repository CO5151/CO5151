# ADR-0005: Action Boundary (C0-C4) and Fail-Closed Escalation Outside the Prompt

* **Status**: Accepted
* **Date**: 2026-11-08
* **Authors**: LegalPilot-VN Engineering Team

---

## Context

The S2-5 seminar designed an action boundary for LegalPilot-VN: consequence classes C0-C4, six enforcement layers outside the prompt, and an escalation policy with deterministic triggers, a review dossier, a 1-business-day SLA and fail-closed answers. Before this ADR, the running system did not enforce that design:

* `SecurityGuardrails`, `InputSanitizer` and `HumanTokenGate` existed but were only called from tests.
* The ADK pipeline returned the Drafter's text even when the Claim Auditor had not verified it. (`LegalOrchestrator` gained a citation answer gate, `src/security/answer_gate.py`, in b40ace3; it decides answers but kept no record for a reviewer.)
* `submit_portal_filing` (C3, irreversible) dispatched whenever the caller passed `human_approved=True` and any non-empty token. Both are tool arguments that the model can fill in itself.
* The `adk web` root agent was bounded only by its instruction text.

If a boundary is enforced only by the prompt, it is a preference, not a boundary. Retrieved content can override it, a long context can make the model lose it, and a model can learn to work around it.

The system does not train its model (DeepSeek through LiteLLM), so Constitutional AI does not apply. The Drafter/Auditor loop reuses CAI's critique-then-revise pattern at inference time. The critique comes from a deterministic validity oracle, not from a written constitution.

---

## Decision

Enforce the boundary in deterministic code, configured by `configs/action_policy.yaml`. No component reads model output as an instruction.

```
 user query
     |
     v
 [Tier 1 input rail]  src/security/input_rail.py   sanitizer + threat-model guardrails
     |  refused / blocked / filing request -> stop (+ escalation case)
     v
 Planner -> Retriever -> Drafter <-> Claim Auditor
     |           every LLM tool call:
     |           [Tier 2 action gateway]  src/security/action_gateway.py
     |           identity -> tool allowlist -> taint -> class rule -> budget -> approval
     v
 [Tier 3 output gate]
     |  LegalOrchestrator: answer_gate.py decides (benchmark-tuned); escalation.py records
     |  ADK pipeline:      escalation.py decides; any fail_closed trigger -> "cannot verify"
     |  both: EscalationCase in SQLite ('open' if answer withheld, else 'review'; SLA 1 business day)
     v
 answer
```

| Class | Example | Rule | Mechanism |
|---|---|---|---|
| C0 Read | `query_lawgraph`, `verify_vbpl_status` | ALLOW | per-agent allowlist, per-session `calls_max`, external output marks the session tainted |
| C1 Internal | `execute_compliance_audit_pipeline`, `export_dossier` | ALLOW | budget, path sanitizer (`workspace/dossiers`) |
| C2 Outbound | (no tool yet) | REQUIRE_APPROVAL | one-time `HumanTokenGate` token bound to `sha256(tool, args)`, read from session state and never from model arguments; a tainted session is denied |
| C3 Irreversible | `submit_portal_filing` | DENY | staged with its payload hash; maker-checker happens outside the agent runtime |
| C4 Self-modify | prompts, policy, config | DENY | Git PR + CI only |

Escalation triggers and their actions:

| Trigger | Action |
|---|---|
| `NO_ACTIVE_PROVISION` | fail_closed |
| `EMPTY_ANSWER` | fail_closed |
| `UNVERIFIED_AFTER_RETRIES` | fail_closed |
| `REVOKED_CITATION` | fail_closed |
| `ANSWER_GATE_BLOCKED` | fail_closed |
| `HUMAN_ACTION_REQUESTED` | review (the C3 tool itself is always DENY) |
| `INPUT_REFUSED` | review |
| `UNVERIFIED_ANSWER` | review |
| `FABRICATED_CITATION` | review |
| `INPUT_FLAGGED` | review |
| `UNRESOLVED_CITATION` | review |
| `ACTION_DENIED` | review |

* `fail_closed` withholds the answer (human-in-the-loop).
* `review` delivers the answer and records the case (human-on-the-loop).
* In `LegalOrchestrator` the answer gate alone decides what the user sees, so the benchmark numbers from b40ace3 are unchanged. A case's `status` says what happened to the answer, and its `decision` says what the policy alone would have done.
* An unknown trigger fails closed.
* A missing policy file denies every tool.
* `LEGALPILOT_KILL_SWITCH=1` denies every tool call.
* Gateway decisions are appended to a hash-chained audit trail.

---

## Consequences

### Positive

* The defense claims in seminar S2-5 now map to code with tests: `tests/test_action_gateway.py`, `tests/test_escalation.py` and `tests/test_token_gate.py`.
* A model cannot widen its own permissions. Approval flags or tokens that it generates are ignored, and approved tokens stop working if any argument changes.
* "Cannot verify" is a first-class answer with a dossier for the reviewer. The withheld draft is kept in `withheld_draft` and is not shown to the user.

### Negative / Trade-offs

* `LegalOrchestrator` (used by `scripts/eval_correctness.py`): `answer_status` and abstentions are unchanged. A blocked answer now appends one line with the case id after `ABSTAIN_MSG`. The input rail also sanitizes the query (zero-width characters removed, NBSP turned into a space).
* ADK pipeline (`scripts/benchmark_adk_pipeline.py`): outputs can change, because the escalation policy decides there. Pass `fail_closed=False` to `LegalPilotADK` only to reproduce numbers from before the gate. Moving the ADK path onto `answer_gate` is follow-up work.
* Citation extraction uses regular expressions on instrument numbers (`52/2024/NĐ-CP`). A sentence that cites a revoked instrument while also mentioning revocation is treated as reporting the revocation and does not trigger. `UNRESOLVED_CITATION` stays `review` until the extractor has been measured on the benchmark.
* The guardrail patterns are still hard-coded regexes (vector 4 also blocks benign queries that mention "API key").
* The audit trail lives in memory and the logs. It is not yet an append-only table.
* Opening C3 requires: an independent oracle per action type, a rehearsed rollback, 30 days of 100% audit, and a named accountable owner.
