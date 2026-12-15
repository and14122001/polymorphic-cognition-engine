# Benchmark and Experimental Plan

## 1. Research questions

- RQ1: Does polymorphic state representation improve useful conceptual coverage?
- RQ2: Do transformation operators discover candidates missed by associative retrieval?
- RQ3: Does goal-conditioned blending improve physically grounded repurposing?
- RQ4: Does complex-amplitude interference outperform matched classical exploration?
- RQ5: Can memory compression reduce resource use without degrading concept reconstruction?

## 2. Baselines

1. Base LLM, single response.
2. Base LLM, multi-sample generation with equal token budget.
3. LLM + ordinary vector retrieval.
4. Typed concept graph + classical random walk/diffusion.
5. Concept transformation operators without interference.
6. Quantum-inspired walk with complex amplitudes.
7. Full PCE.

Where possible, hold model, prompt, candidate budget, graph, compute budget and stopping criteria constant.

## 3. Task families

- Object affordance discovery and repurposing.
- Part-level affordance selection.
- Alternative Uses Test.
- Remote Associates Test.
- Candle Problem / insight tasks.
- Design-by-analogy and cross-domain transfer.
- Constraint mutation and counterfactual reasoning.
- Unfamiliar-object inference from material, geometry and physical attributes.
- Concept boundary shift: change the definition or system boundary and test whether new roles emerge.

## 4. Metrics

Report metrics separately; avoid one opaque creativity score.

- Novelty: semantic/structural distance from known canonical uses.
- Relevance: satisfaction of the stated goal.
- Affordance correctness: correct part/property/mechanism.
- Physical feasibility: force, geometry, material, energy and environmental constraints.
- Constraint coverage: all required conditions met.
- Diversity: distinct mechanisms, not paraphrase count.
- Provenance: traceability of each inferred feature.
- Calibration: confidence versus actual validity.
- Cost: latency, tokens, memory, CPU/GPU use.
- Human rating: blinded novelty, usefulness and plausibility.

## 5. Ablations

- Remove polymorphic state representation.
- Remove each transformation operator family.
- Remove goal conditioning.
- Remove grounding/feasibility validation.
- Replace complex amplitudes with classical probabilities.
- Randomize phases.
- Remove path provenance.
- Compare compressed vs uncompressed memory.

## 6. Statistical protocol

- Predefine primary outcomes before test runs.
- Use held-out task sets and fixed random seeds.
- Report confidence intervals and effect sizes, not only p-values.
- Correct for multiple comparisons where applicable.
- Include failed runs and negative results.
- Separate model-generated judge scores from human ratings.
- Avoid benchmark contamination; document any overlap with training or prompt examples.

## 7. Initial acceptance gates

No universal numeric threshold is asserted before baseline variance is measured. First run pilot experiments to estimate variance, then preregister minimum meaningful effect sizes.

A module is not accepted merely because:
- it generates more candidates;
- it increases entropy;
- it finds semantically distant words;
- an LLM judge prefers its prose.

It must improve at least one preregistered task outcome without unacceptable regressions in feasibility, safety, cost or reproducibility.
