# Architecture Overview

**Status:** `INTEGRATION_HYPOTHESIS`  
**Version:** 0.1 research scaffold

## 1. Problem framing

The target capability is not generic brainstorming. It is the ability to reinterpret an input concept through multiple latent roles and contexts, derive non-canonical affordances, transform concept structure, combine distant but compatible structures, and test resulting hypotheses against constraints.

Example input: a screwdriver.

A shallow system returns canonical attributes (handle, shaft, tip; turning screws). PCE should additionally reason about:
- part-level affordances (shaft stiffness, tip geometry, handle torque transfer);
- material and physical properties;
- alternative goals and environmental constraints;
- structural analogies (lever, probe, wedge, conductor);
- transformations (remove handle, change scale, alter tip, add sensor);
- feasibility and risk.

## 2. Proposed modules

### M1 — Concept decomposition
Converts input into a typed representation:
`Entity`, `Part`, `Property`, `Relation`, `Affordance`, `Constraint`, `Context`, `Goal`.
Each assertion carries provenance, confidence, and epistemic status.

### M2 — Polymorphic state space
Represents several concurrent interpretations of one concept. A state is not simply a synonym; it is a structured hypothesis about role, function, context, and active constraints.

Candidate representation:
`state = (features, roles, relations, context, goal, confidence, provenance)`

### M3 — Transformation operators
Operators alter the representation itself:
- `DECOMPOSE`: split whole into parts/subsystems.
- `INVERT`: reverse a function, flow, or role.
- `SCALE`: change scale while preserving selected invariants.
- `SUBSTITUTE`: replace material/component while retaining target behavior.
- `TRANSFER`: map a relation or mechanism from another domain.
- `RELAX_CONSTRAINT`: temporarily remove one assumption, then reintroduce reality checks.
- `RECOMBINE`: compose compatible parts/roles.
- `BOUNDARY_SHIFT`: change what counts as the object/system.

Each operator must declare preconditions, changed fields, invariants, and expected failure modes.

### M4 — Path exploration and interaction
Baseline: classical graph search, random walk, diffusion, beam search and diversity-aware sampling.

Experimental backend: complex-amplitude state evolution over a semantic graph. This is a quantum-inspired mathematical model, not physical quantum computation. It must be compared against matched classical baselines. A phase/interference mechanism is only useful if it improves task-relevant outcomes, not simply exploration entropy.

### M5 — Goal-conditioned blending
Selects features from multiple source concepts based on a goal and context. It should explain why a feature was inherited, what role it plays, and which constraints it satisfies.

### M6 — Grounding and falsification
Tests candidate concepts against:
- physical laws and material properties;
- geometric and mechanical constraints;
- energy, force, temperature and environmental conditions;
- task-specific requirements;
- safety and practicality.
Unknown facts remain explicitly unknown; generated claims are not silently promoted to facts.

### M7 — Evaluation and memory
Stores successful and failed transformations with provenance. Memory must preserve not only concepts but also the reasoning path, constraints, evidence, and failure conditions.

## 3. Research hypotheses

| ID | Hypothesis | Status | Falsification |
|---|---|---|---|
| H1 | Multi-state concept representations improve coverage of non-canonical interpretations over single-vector retrieval. | `NOVEL_HYPOTHESIS` | No gain over matched multi-sample LLM / graph baseline. |
| H2 | Goal-conditioned affordance blending improves physically grounded repurposing. | `INTEGRATION_HYPOTHESIS` | No gain on held-out affordance tasks or feasibility drops. |
| H3 | Transformation operators expose useful candidates missed by associative retrieval. | `NOVEL_HYPOTHESIS` | Operators only generate paraphrases or invalid outputs. |
| H4 | Complex-amplitude interference improves remote but relevant concept discovery. | `INTEGRATION_HYPOTHESIS` | No statistically reliable gain over matched classical diffusion. |
| H5 | Phase-aware compression can preserve interaction behavior at lower memory cost. | `NOVEL_HYPOTHESIS` | Compression causes unstable phase error or no practical memory/latency gain. |

## 4. Non-goals

- No claim to reproduce human consciousness.
- No claim that brains perform quantum computation.
- No claim of quantum speedup on classical hardware.
- No assumption that TurboQuant preserves complex phase.
- No claim that more generated ideas imply more creativity.
- No claim of novelty/patentability before prior-art review.

## 5. Data flow contract

Every candidate should include:
- `candidate_id`
- `source_concepts`
- `transformation_trace`
- `goal_context`
- `inherited_features`
- `predicted_affordances`
- `constraints_checked`
- `evidence`
- `uncertainties`
- `novelty_estimate`
- `feasibility_estimate`
- `rejection_reasons`

The engine must support abstention when evidence is insufficient.
## 6. Recursive Cognitive Feedback Engine (RCFE): cross-cutting control plane

RCFE is a cross-cutting control and learning mechanism spanning **M1–M7**. It is not a post-processing memory feature and not a separate autonomous Agent. The Orchestrator controls the lifecycle; deterministic services enforce record integrity, update scope, version transitions, evaluation gates and rollback.

### 6.1 Integrated forward and backward paths

**Forward cognition** builds a representation, explores alternatives, transforms and blends concepts, then makes a prediction.

**Backward cognition** compares the immutable prediction with independent observations, validates the result, attributes error, selects a scoped correction, and re-enters exploration.

~~~text
RECEIVED → DECOMPOSED → EXPLORED → TRANSFORMED → SYNTHESIZED
                                                   |
                                                   v
PREDICTED → GROUNDED → OBSERVED → VALIDATED → ATTRIBUTED
                                                |
                   +----------------------------+----------------------+
                   |                            |                      |
              L1 STATE UPDATE             L2 MODEL REVISION      L3 ARCHITECTURE REVIEW
                   |                            |                      |
                   +----------------------------+----------------------+
                                                |
                                          RE-EXPLORED
                                                |
                                          RE-EVALUATED
                                                |
                                     CRITIQUED → EVALUATED
                                                |
                                            COMPLETED
~~~

A successful validation may proceed directly to critique and evaluation. A failed validation must be attributed before correction. UNKNOWN is not PASS: it may produce PARTIAL, NEEDS_INPUT or a bounded retry, depending on the missing evidence.

### 6.2 Update scopes — never conflate them

| Scope | What changes | Typical trigger | Promotion rule |
|---|---|---|---|
| L1 STATE | Current ConceptState / Candidate instance, local attributes, relations, confidence or feasibility | Task-specific mismatch or new evidence | Validate updated candidate; do not mutate shared rules |
| PARAMETER | Numeric parameters or calibrated weights within an existing model | Measured parameter/calibration error | Version parameters and test on held-out data |
| L2 MODEL_STRUCTURE | Reusable concept schema, relation types, operator preconditions/invariants, search, synthesis or validator rules | Repeated, attributable failure pattern or strong independent evidence | Stage a model diff; run regression, adversarial and held-out tests; promote or rollback |
| L3 ARCHITECTURE | Fundamental concept representation or reasoning architecture | Current representational space cannot express a problem class | Offline competing architecture experiment; independent evaluation and explicit approval |

One failed candidate is not sufficient evidence to rewrite a reusable operator. A correction must declare exactly one primary update scope; coupled changes must be separately versioned and attributable.

### 6.3 Canonical RCFE services

- **Prediction Manager:** immutable prediction ID, input snapshot, expected outcome, uncertainty, model/version and predeclared criteria.
- **Observation Manager:** append-only independent observations with source type, collection time, provenance and quality.
- **Validation Engine:** deterministic or evidence-backed comparison returning PASS / FAIL / UNKNOWN.
- **Error Attribution Engine:** multi-cause taxonomy, confidence, evidence and unresolved alternatives.
- **Recursive State Updater:** scoped L1 updates with explicit state diffs.
- **Model Revision Engine:** staged L2 patches; never silently changes active rules.
- **Meta-Learning Controller:** proposes cross-task changes from validated evidence; does not self-authorize promotion.
- **Version & Rollback Manager:** preserves known-good versions and reversible promotion history.
- **Re-evaluation Engine:** held-out, regression, adversarial and counterexample evaluation.

### 6.4 Canonical task lifecycle

The detailed state machine is defined in docs/agents/orchestration-and-state-machine.md. The canonical order is:

SYNTHESIZED → PREDICTED → GROUNDED → OBSERVED → VALIDATED → ATTRIBUTED

Then either:
- PASS → CRITIQUED → EVALUATED → COMPLETED;
- FAIL → scoped STATE_UPDATED, MODEL_REVISION_PROPOSED or offline ARCHITECTURE_REVIEW;
- correction → RE-EXPLORED → EXPLORED (new iteration) → PREDICTED ... → RE-EVALUATED;
- UNKNOWN → PARTIAL / NEEDS_INPUT / bounded retry, never silently PASS.

### 6.5 Immutable records and epistemic separation

Prediction, observation, validation and attribution records are append-only. A correction creates a new record/version linked to its parent; it never overwrites the original prediction or observation.

Observation records must identify whether evidence is measured, externally sourced, simulated or model-generated. Only evidence meeting the predeclared independence policy may validate the prediction. A model's own generated text cannot be recycled as an independent observation. Simulations are useful but remain simulation outputs, not physical measurements.

Minimum lineage: run_id, candidate_id, prediction_id, observation_id, validation_id, attribution_id, concept_state_version, model_id, model_version, parent_model_version, timestamps, criteria version, evidence references, input snapshot hash and decision rationale.

### 6.6 Error attribution taxonomy

Attribution must consider evidence quality/distribution shift; decomposition/missing feature; representation/schema insufficiency; operator precondition/invariant; exploration coverage; synthesis conflict; prediction/calibration; validator/simulator assumptions; goal/context/constraint ambiguity; and execution/runtime failure. Multiple causes and UNKNOWN are valid outcomes.

### 6.7 Bounded recursion and anti-self-confirmation

- Predictions are immutable; observations are independently sourced.
- State, parameter, model-structure and architecture changes are separately versioned.
- Model promotion requires predeclared thresholds and independent held-out evaluation.
- Preserve counterexamples, rejected hypotheses and negative results.
- Reserve exploration budget for alternatives outside the current model's preferred region.
- Bound cycles, revisions, candidates, wall time, tokens, tools and cost.
- Stop on no improvement, insufficient evidence, safety failure or budget exhaustion.
- Keep the prior known-good model active until promotion passes; failed revisions rollback exactly.

### 6.8 Research status

RCFE as a PCE-wide integration is an **INTEGRATION_HYPOTHESIS**. Recursive estimation, prediction-error learning and model-structure selection are established research areas; the combined architecture and its claimed benefits remain unvalidated. Do not claim autonomous self-improvement until controlled, held-out experiments demonstrate it.

### 6.9 Research references

- Pillonetto, Chen & Ljung (2026), *A unified view of system identification in the learning era*: https://www.nature.com/articles/s44287-026-00345-z
- Neacsu et al. (2026), *Reviewing Structure Learning in and Out of the Active Inference Framework*: https://link.springer.com/article/10.1007/s11023-026-09787-8
- Friston et al. (2026), *Active inference and artificial reasoning*: https://doi.org/10.1038/s41467-026-77209-5
- Lotfi et al. (2026), *A two-stage learning framework for piecewise affine system identification*: https://doi.org/10.1016/j.isatra.2026.09.038
