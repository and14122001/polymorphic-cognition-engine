# Literature Review and Prior Art Map

Last reviewed: 2026-12-15  
This is a research map, not an exhaustive systematic review. Publication status and evidence type are recorded separately.

## A. Affordance-based creative tool use

### CreativityBench
Qian et al. (2026), *CreativityBench: Evaluating Agent Creative Reasoning via Affordance-Based Tool Repurposing*. arXiv:2605.02910.

- Project: https://creativitybench.github.io/
- Code: https://github.com/CreativityBench/CreativityBench
- Paper: https://arxiv.org/abs/2605.02910
- Reports 4K entities, 150K+ affordance annotations and 14K generated tasks.
- Key implication: selecting a plausible object is easier than identifying the correct part, affordance, physical mechanism and conditions.
- Evidence type: benchmark and empirical model evaluation.
- Reuse: inspect dataset and code licenses before importing assets or tasks.

## B. Quantum-inspired semantic exploration

### Quantum interference on semantic graphs
Pavone & Faro (2025), *Modeling the Emergence of Insight via Quantum Interference on Semantic Graphs*, Mathematics 13(19), 3171.

- Paper: https://www.mdpi.com/2227-7390/13/19/3171
- Institutional record: https://iris.unipa.it/handle/10447/692035
- Uses continuous-time quantum walks over weighted semantic graphs.
- Evaluates Candle Problem, Remote Associates Test triads and Alternative Uses.
- Reports differences from classical diffusion on target probability and exploration measures.
- Evidence type: computational cognitive model; not evidence of quantum processing in the brain.
- Reproduction requirement: matched classical baselines, normalized generators, common time horizon and ablations.

## C. Conceptual blending and embodied cognition

### Conceptual blending in humans and language models
Lynn (2026), *Conceptual blending in humans and language models*, Frontiers in Psychology 17:1849083.

- Paper: https://doi.org/10.3389/fpsyg.2026.1849083
- Full text: https://pmc.ncbi.nlm.nih.gov/articles/PMC13461484/
- Proposes that human blending is constrained by goals and perceived affordances; discusses predictive processing and a vector-symbolic toy implementation.
- Contrasts embodied generative-causal blending with distributionally novel LLM blends.
- Evidence type: conceptual analysis plus toy model, not a large-scale benchmark.
- Relevance: goal-conditioned feature inheritance, affordance grounding, prediction-error feedback.

## D. Structural concept collision

### Concept Collider
Wahl / Emergence Lab (2026), *Introducing the Concept Collider: A White-Box Computational Framework for Targeted Creative Emergence* (ICCC 2026 peer-reviewed short paper) and extended preprint.

- Publications: https://emergencelab.org/publications.html
- Describes fracture-targeted collision, semantic distance, fracture homology and STRETCH → MAP → TARGET → COLLIDE.
- Extended version reports validation on 424 collisions with adversarial controls.
- Evidence type: peer-reviewed short paper plus extended preprint; inspect the exact version before relying on claims.
- Relevance: structural tension and interpretable concept recombination.

## E. Vector and KV memory compression

### TurboQuant
Zandieh & Mirrokni (Google Research, 2026-03-24), *TurboQuant: Redefining AI efficiency with extreme compression*.

- Official overview: https://research.google/blog/turboquant-redefining-ai-efficiency-with-extreme-compression/
- Research topic: https://research.google/
- Relevance to PCE: potential memory/vector compression only.
- Boundary: TurboQuant is not a creativity algorithm, does not itself create multi-state concepts, and no phase-preserving behavior is assumed.
- Integration must be evaluated separately for fidelity, latency, memory and downstream reasoning.

## F. Research gaps to investigate

1. Concept representation that preserves multiple functional/causal interpretations.
2. Operators that transform concept boundaries, not merely traverse existing links.
3. Goal-conditioned affordance recombination with explicit physical constraints.
4. Interference models compared fairly against classical nonlinear exploration.
5. Evaluation of conceptual novelty separately from physical feasibility and usefulness.
6. Provenance-aware memory that retains failed transformations and counterexamples.

## Evidence discipline

For every future source, record:
- exact title, authors, date, venue and DOI/arXiv identifier;
- peer-reviewed / preprint / project page / code artifact status;
- method and benchmark;
- sample size and limitations;
- source URL and access date;
- claims directly supported versus our interpretation.

Do not cite project marketing pages as peer-reviewed evidence. Do not infer a paper's results from its abstract alone when detailed claims are important.


## G. AI-assisted theory discovery and formal verification

### OpenAI Math research repository (primary-source research artifacts)

- Repository: https://github.com/openai/math
- Research history: https://github.com/openai/math/blob/main/history.md
- Lean formalization index: https://github.com/openai/math/blob/main/lean/formalization.yaml
- Example family: Arithmetic Tensor Geometry (December 2026): https://github.com/openai/math/tree/main/preprints/Arithmetic-tensor-geometry-December-11-2026
- Relevance: illustrates a workflow in which a mathematical framework is developed, applied across problem families, and accompanied by selected formal proof artifacts.
- Evidence type: primary research repository and preprints; each manuscript and formalization requires individual scope review and independent mathematical scrutiny.
- PCE implication: represent definitions, assumptions, derivations, formal statements, counterexamples and theorem lineage as inspectable data. Separate kernel acceptance from whether the formal statement faithfully represents the informal claim.
- Boundary: the existence of a public manuscript or Lean artifact is not, by itself, proof of novelty, correctness of every informal claim, or independent community acceptance.

### Lean 4

- Documentation: https://lean-lang.org/documentation/
- Community libraries and resources: https://leanprover-community.github.io/
- Relevance: a candidate backend for machine-checkable formal statements and proofs in M6.
- Evidence type: language, theorem-proving environment and library ecosystem.
- PCE implication: keep formal verification behind a replaceable adapter; record toolchain, imports, axioms, exact statement, source hash and build result.
- Boundary: a kernel-accepted proof validates the formalized proposition under its dependencies; statement fidelity and mathematical relevance require separate review.

This section is a prior-art entry point, not a claim that PCE's proposed Theory Discovery integration is established. See [Theory Discovery Extension](theory-discovery-extension.md) for the proposed contracts and benchmark.
