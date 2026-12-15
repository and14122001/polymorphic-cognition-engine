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
## 6. Recursive Cognitive Feedback Engine (RCFE)

**RCFE is a cross-cutting control and learning mechanism of PCE, not a post-processing memory feature.** It closes the loop between concept generation, prediction, independent observation, validation, error attribution, correction, and renewed exploration.

### 6.1 Bidirectional cognitive loop

- **Forward path:** Concept Representation → Polymorphic Exploration → Transformation → Synthesis → Prediction.
- **Backward path:** Independent Observation → Validation → Error Attribution → State / Model / Goal Correction → Re-exploration.

Canonical cycle:

~~~text
OBSERVE → EXPLORE → TRANSFORM → PREDICT → VALIDATE
        → ATTRIBUTE → CORRECT → RE-EXPLORE → RE-EVALUATE
~~~

A prediction is a versioned, immutable claim about an expected outcome. Validation must use observations, evidence, or experiments independent of the prediction-generating model. A model-generated statement cannot be recycled as an observation.

### 6.2 Three distinct update targets

1. **State Update (L1):** revise the current concept instance: attributes, relations, confidence, candidate feasibility, or context-specific affordances.
2. **Model Revision (L2):** revise the reusable cognitive model: concept types, relation schema, transformation operators and preconditions, invariants, search policy, synthesis rules, or validation rules.
3. **Architecture Revision (L3):** compare alternative representational or reasoning architectures when the current representation cannot adequately express the problem. Promote, retain, or roll back only after independent evaluation.

A single failed candidate normally triggers diagnosis and possibly a state update; it does not automatically justify changing a reusable operator or the architecture. Repeated, attributable failure patterns may justify a model revision.

### 6.3 Error attribution

Initial categories: observation/evidence quality or distribution shift; concept decomposition or missing feature; representation/schema insufficiency; transformation operator precondition or invariant violation; exploration/search coverage; synthesis/blending conflict; prediction model or calibration; validator/simulator assumptions; goal/context/constraint ambiguity; execution/tool/runtime failure.

An error may have multiple causes or remain unattributed. Preserve UNKNOWN rather than forcing a diagnosis.

### 6.4 Abstract update model

For prediction model f, concept state S, model parameters θ, and independently observed outcome y:

~~~text
ŷ_t = f(S_t, θ_t, M_t)
e_t = y_t - ŷ_t
S_(t+1) = U_state(S_t, e_t, evidence_t)
θ_(t+1) = U_parameter(θ_t, e_t, evidence_t)
M_(t+1) = U_model(M_t, attribution_t, evidence_t)
~~~

These are typed update functions, not a claim that symbolic concept structures can be safely updated by vector addition or gradient descent. Structural revisions require explicit diffs, rationale, versioning, and tests.

### 6.5 Anti-self-confirmation invariants

- Immutable prediction records: never overwrite the original prediction after observing the outcome.
- Independent observations: distinguish observed data from generated hypotheses and simulated outcomes.
- Provenance: retain evidence references, timestamps, source quality, and transformation lineage.
- Versioned model: every promoted revision receives a new model/version identifier.
- Independent evaluation: do not validate a revision only on the examples that motivated it.
- Rollback: preserve the prior known-good model and a reversible promotion record.
- Counterexamples and exploration diversity: retain disconfirming evidence and reserve exploration budget for alternatives not selected by the current model.
- Bounded recursion: enforce iteration, time, tool, and compute budgets; stop on non-improvement or unresolved uncertainty.

### 6.6 Research status

RCFE as a PCE-wide integration is an **INTEGRATION_HYPOTHESIS**. Recursive estimation, prediction-error learning, and model-structure selection are established research areas; their combination into a polymorphic concept engine and its claimed benefits remain to be tested. No claim of autonomous self-improvement is made until controlled, held-out experiments demonstrate it.

### 6.7 Research references

- Pillonetto, Chen & Ljung (2026), *A unified view of system identification in the learning era*, Nature Reviews Electrical Engineering: https://www.nature.com/articles/s44287-026-00345-z
- Neacsu et al. (2026), *Reviewing Structure Learning in and Out of the Active Inference Framework*, Minds and Machines: https://link.springer.com/article/10.1007/s11023-026-09787-8
- Friston et al. (2026), *Active inference and artificial reasoning*, Nature Communications: https://doi.org/10.1038/s41467-026-77209-5
- Lotfi et al. (2026), *A two-stage learning framework for piecewise affine system identification*, ISA Transactions: https://doi.org/10.1016/j.isatra.2026.09.038
