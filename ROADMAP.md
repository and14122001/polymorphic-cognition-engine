# Roadmap

## Milestone 0 — Research foundation (current)
- [x] Define research scope and terminology.
- [x] Separate established methods from hypotheses.
- [x] Create architecture and literature map.
- [ ] Verify licenses and reuse conditions for each benchmark/dataset.
- [ ] Freeze baseline task protocol and preregister metrics.

**Exit criteria:** every proposed module has a falsifiable hypothesis, inputs/outputs, baseline, and failure condition.

## Milestone 1 — Concept representation and immutable contracts
- [ ] Define typed concept schema: entity, part, property, relation, affordance, constraint, context, goal.
- [ ] Implement concept decomposition interface.
- [ ] Implement provenance and confidence tracking.
- [ ] Add JSON schema validation and serialization tests.
- [ ] Define versioned Prediction, Observation, ValidationResult and ErrorAttribution contracts.
- [ ] Distinguish measured, externally sourced, simulated and model-generated records.

**Exit criteria:** unfamiliar objects can be represented without assuming canonical use; prediction and observation records are typed and epistemically distinguishable.

## Milestone 2 — Classical exploration baseline
- [ ] Implement typed graph and weighted edges.
- [ ] Implement classical random walk / diffusion baseline.
- [ ] Implement transformation operators: decompose, invert, scale, substitute, transfer, recombine.
- [ ] Add diversity, novelty, relevance and redundancy metrics.

**Exit criteria:** deterministic, reproducible candidate generation with traceable paths.

## Milestone 3 — Goal-conditioned conceptual blending
- [ ] Implement goal/context-conditioned feature selection.
- [ ] Implement affordance composition.
- [ ] Add counterfactual and constraint-change tasks.
- [ ] Preserve source-feature lineage and unresolved conflicts.

**Exit criteria:** measurable improvement over unconditioned blending on held-out tasks.

## Milestone 4 — Grounding and independent validation
- [ ] Add material / geometry / force / energy constraint adapters.
- [ ] Add simulator or rule-based feasibility checks.
- [ ] Separate factual evidence from generated hypotheses.
- [ ] Define independent observation criteria and PASS / FAIL / UNKNOWN semantics.
- [ ] Add adversarial tests for physically impossible suggestions.

**Exit criteria:** novelty gains do not cause unacceptable feasibility or safety regressions; validation cannot self-confirm generated predictions.

## Milestone 5 — Recursive Cognitive Feedback Engine (RCFE)
RCFE is a core cross-cutting control and learning layer, not a Memory feature and not dependent on quantum-inspired exploration.

- [ ] Implement immutable prediction and append-only observation records.
- [ ] Implement validation results and multi-cause / UNKNOWN error attribution.
- [ ] Implement L1 scoped state updates with versioned diffs.
- [ ] Implement bounded re-exploration and re-evaluation.
- [ ] Implement L2 staged model revisions for schemas, operators, search, synthesis and validators.
- [ ] Require held-out, adversarial and regression gates before model promotion.
- [ ] Implement exact rollback to the prior known-good model version.
- [ ] Define L3 alternative-architecture research protocol with isolated experimental branches.
- [ ] Add deterministic replay, recursion budgets and explicit stop reasons.

**Exit criteria:** one complete prediction → independent observation → validation → attribution → scoped correction → re-exploration → independent re-evaluation cycle passes immutable-history, no-self-confirmation, regression, rollback and replay tests.

## Milestone 6 — Quantum-inspired path interaction (independent research track)
- [ ] Implement complex-amplitude semantic walk as a separate experimental backend.
- [ ] Compare with matched classical diffusion and random-walk baselines.
- [ ] Test phase assignment sensitivity and normalization.
- [ ] Run ablations: no phase, random phase, learned phase, fixed phase.

**Exit criteria:** statistically reliable gain on preregistered metrics, not merely more entropy or farther exploration. RCFE must work with the classical baseline; no quantum backend is a prerequisite.

## Milestone 7 — LLM and Agent runtime integration
- [ ] Define model-agnostic adapter.
- [ ] Implement Orchestrator state machine, budgets and event log.
- [ ] Implement four-role MVP: Orchestrator, Analyst, Explorer, Validator.
- [ ] Add OpenAI-compatible local endpoint adapter after endpoint contract tests.
- [ ] Add model/provider fallback with schema and quality gates.
- [ ] Evaluate model-only, single-agent PCE and multi-agent PCE.
- [ ] Integrate RCFE services through deterministic Orchestrator-controlled transitions.

**Exit criteria:** end-to-end run is reproducible from manifest; agent split demonstrates measurable value; no Agent can bypass RCFE transition gates.

## Milestone 8 — Memory and compression research
- [ ] Establish uncompressed memory baseline.
- [ ] Preserve append-only predictions, observations, attribution and model-version lineage.
- [ ] Evaluate vector quantization separately from reasoning quality.
- [ ] Test TurboQuant-compatible storage only where implementation/license permits.
- [ ] Measure retrieval fidelity, latency, memory and downstream reasoning.

**Exit criteria:** compression does not materially degrade concept provenance, immutable history or retrieval fidelity.

## Milestone 9 — L4 Multi-generation Evolutionary Recursion

L4 evolves complete PCE system versions across multiple generations. L3 proposes and compares architecture candidates; L4 maintains a lineage-aware population and tests whether validated changes accumulate into durable, transferable system improvement.

- [ ] Define EvolutionCampaign, Generation, SystemGenome, Variant, Lineage, FitnessVector and Archive schemas.
- [ ] Define the evolvable genome boundary: concept schema, operators, exploration/search policy, synthesis policy, validator adapters, memory policy and orchestration configuration; production secrets and unrestricted tool permissions are excluded.
- [ ] Implement isolated mutation and recombination operators with explicit compatibility constraints.
- [ ] Implement multi-objective selection and Quality-Diversity archive; preserve distinct capability niches rather than selecting by one scalar score.
- [ ] Implement champion/challenger, Pareto-front and diversity-preservation policies.
- [ ] Run at least three consecutive generations with immutable parent-child lineage and reproducible manifests.
- [ ] Evaluate each generation on frozen held-out, adversarial, regression and out-of-distribution task suites.
- [ ] Require cross-generation transfer and retention tests; detect catastrophic forgetting, reward hacking and diversity collapse.
- [ ] Keep evaluator, hidden test sets and promotion policy outside candidate-controlled mutation.
- [ ] Add generation-level budget, stop, rollback and human approval gates; no autonomous production deployment.

**Exit criteria:** a multi-generation run demonstrates reproducible, statistically supported improvement over a compute-matched fixed-system baseline on held-out tasks, without violating safety floors or collapsing capability diversity; every promoted version is reversible and fully traceable. Otherwise report NO_DEMONSTRATED_EVOLUTION.

## Milestone 10 — Release
- [ ] Public benchmark card and dataset documentation.
- [ ] Reproduction scripts and environment lock.
- [ ] Model/data cards and limitations.
- [ ] Versioned technical report and release checklist.
- [ ] Publish negative results and known failure modes.

**Exit criteria:** all critical tests pass; L1–L4 capabilities and limitations are described accurately; no unverified autonomous self-improvement claims.

## Agent development documentation

See [docs/agents/README.md](docs/agents/README.md) for architecture, role contracts, orchestration state machine, tool security, implementation plan and acceptance tests.


## Parallel Research Track — Theory Discovery (design only)

This track extends research capability across M1–M7 and RCFE. It does not add M8, alter L1–L4, renumber Milestones 0–10, or block the core implementation roadmap. Full contracts and safeguards: [Theory Discovery Extension](docs/research/theory-discovery-extension.md).

- [ ] **T0 — Data contracts:** Definition, Axiom, Assumption, Relation, Invariant, Conjecture, Derivation, Counterexample and TheoryGenome schemas; provenance and immutable lineage tests.
- [ ] **T1 — Definition discovery:** typed REDEFINE, ABSTRACT, RELATION_DISCOVERY and INVARIANT_DISCOVERY operators; test structural alternatives rather than paraphrase volume.
- [ ] **T2 — Theory construction:** assemble versioned candidate theories, dependency graphs, conjectures and derivation traces.
- [ ] **T3 — Falsification and formalization:** counterexample search, consistency checks and optional Lean adapter; separate kernel acceptance from statement fidelity.
- [ ] **T4 — Cross-domain transfer:** explicit mappings, preserved invariants, target-domain consequences and independent validation.
- [ ] **T5 — Recursive theory evolution:** use existing RCFE lifecycle; later compare Theory Discovery system variants through L4 under frozen independent evaluation.

**Entry point:** begin with T0 contracts. No autonomous theorem-generating Agent, automatic theory promotion or claim of demonstrated mathematical discovery is authorized by this design. Each stage requires its own benchmark and acceptance evidence.
