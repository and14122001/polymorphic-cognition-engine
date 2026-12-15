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
