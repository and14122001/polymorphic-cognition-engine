# Roadmap

## Milestone 0 — Research foundation (current)
- [x] Define research scope and terminology.
- [x] Separate established methods from hypotheses.
- [x] Create architecture and literature map.
- [ ] Verify licenses and reuse conditions for each benchmark/dataset.
- [ ] Freeze baseline task protocol and preregister metrics.

**Exit criteria:** every proposed module has a falsifiable hypothesis, inputs/outputs, baseline, and failure condition.

## Milestone 1 — Concept representation
- [ ] Define typed concept schema: entity, part, property, relation, affordance, constraint, context, goal.
- [ ] Implement concept decomposition interface.
- [ ] Implement provenance and confidence tracking.
- [ ] Add JSON schema validation and serialization tests.

**Exit criteria:** unfamiliar objects can be represented without assuming canonical use.

## Milestone 2 — Classical exploration baseline
- [ ] Implement typed graph and weighted edges.
- [ ] Implement classical random walk / diffusion baseline.
- [ ] Implement transformation operators: decompose, invert, scale, substitute, transfer, recombine.
- [ ] Add diversity, novelty, relevance and redundancy metrics.

**Exit criteria:** deterministic, reproducible candidate generation with traceable paths.

## Milestone 3 — Goal-conditioned conceptual blending
- [ ] Implement goal/context-conditioned feature selection.
- [ ] Implement affordance composition.
- [ ] Implement prediction-error / constraint feedback loop.
- [ ] Add counterfactual and constraint-change tasks.

**Exit criteria:** measurable improvement over unconditioned blending on held-out tasks.

## Milestone 4 — Quantum-inspired path interaction
- [ ] Implement complex-amplitude semantic walk as a separate experimental backend.
- [ ] Compare with matched classical diffusion and random-walk baselines.
- [ ] Test phase assignment sensitivity and normalization.
- [ ] Run ablations: no phase, random phase, learned phase, fixed phase.

**Exit criteria:** statistically reliable gain on preregistered metrics, not merely more entropy or farther exploration.

## Milestone 5 — Grounding and validation
- [ ] Add material / geometry / force / energy constraint adapters.
- [ ] Add simulator or rule-based feasibility checks.
- [ ] Separate factual evidence from generated hypotheses.
- [ ] Add adversarial tests for physically impossible suggestions.

**Exit criteria:** novelty gains do not cause unacceptable feasibility or safety regressions.

## Milestone 6 — LLM and Agent runtime integration
- [ ] Define model-agnostic adapter.
- [ ] Implement Orchestrator state machine, budgets and event log.
- [ ] Implement four-role MVP: Orchestrator, Analyst, Explorer, Validator.
- [ ] Add OpenAI-compatible local endpoint adapter after endpoint contract tests.
- [ ] Add model/provider fallback with schema and quality gates.
- [ ] Evaluate model-only, single-agent PCE and multi-agent PCE.

**Exit criteria:** end-to-end run is reproducible from manifest; agent split demonstrates measurable value.

## Milestone 7 — Memory and compression research
- [ ] Establish uncompressed memory baseline.
- [ ] Evaluate vector quantization separately from reasoning quality.
- [ ] Test TurboQuant-compatible storage only where implementation/license permits.
- [ ] Measure retrieval fidelity, latency, memory and downstream reasoning.

**Exit criteria:** compression does not materially degrade concept provenance or retrieval fidelity.

## Milestone 8 — Release
- [ ] Public benchmark card and dataset documentation.
- [ ] Reproduction scripts and environment lock.
- [ ] Model/data cards and limitations.
- [ ] Versioned technical report and release checklist.

## Agent development documentation

See [docs/agents/README.md](docs/agents/README.md) for architecture, role contracts, orchestration state machine, tool security, implementation plan and acceptance tests.
## Milestone 9 — Recursive Cognitive Feedback Engine (RCFE) — core capability

- [ ] Define immutable Prediction, independent Observation, ValidationResult and ErrorAttribution schemas.
- [ ] Implement append-only provenance and versioned concept/candidate state.
- [ ] Implement L1 scoped state recursion.
- [ ] Implement error attribution with multi-cause and UNKNOWN outcomes.
- [ ] Implement L2 staged model revisions for schemas, operators, search, synthesis and validators.
- [ ] Add held-out, adversarial and regression evaluation gates.
- [ ] Add model promotion, rollback, checkpoint and deterministic replay.
- [ ] Define L3 alternative-architecture research protocol.
- [ ] Add bounded recursion and explicit stop reasons.

**Exit criteria:** one end-to-end recursive correction cycle passes immutable-history, independent-observation, attribution, state/model-scope, held-out evaluation, rollback and replay tests. RCFE is a core cross-cutting capability; it must not be deferred to the Memory milestone.
