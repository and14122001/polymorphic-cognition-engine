# Theory Discovery Extension

**Status:** `INTEGRATION_HYPOTHESIS`  
**Version:** 0.1  
**Scope:** Research capability spanning M1–M7 and RCFE; later evaluated by L1–L4.  
**Implementation status:** Design only. No theory-discovery runtime or Lean adapter is implemented by this document.

## 1. Purpose

Extend PCE from polymorphic concept discovery and transformation toward **theory discovery and construction**: finding useful definitions, structural relations, invariants, conjectures and explanatory frameworks; deriving consequences; actively seeking counterexamples; and revising or transferring candidate theories under independent evaluation.

This is a capability extension across the existing architecture, **not a new M8 module** and not a parallel cognitive engine. It does not change M1–M7, the canonical RCFE task lifecycle, or L1–L4 recursion semantics.

The target is not unconstrained theorem generation. A theory candidate must be explicit enough to inspect, derive from, challenge, formalize where possible, and compare with alternatives.

## 2. Research boundary and evidence discipline

Use the repository's research-status labels:

- `ESTABLISHED`: supported by established literature or independently reproducible methods.
- `REPRODUCED`: reproduced by this project with recorded protocol and artifacts.
- `INTEGRATION_HYPOTHESIS`: integration of known methods not yet validated as a whole.
- `NOVEL_HYPOTHESIS`: a proposed mechanism whose novelty and effectiveness remain unverified.
- `FAILED`: a tested approach that did not meet its predeclared criteria.

Theory Discovery as a PCE-wide integration is currently `NOVEL_HYPOTHESIS`. The individual ingredients—formal specification, automated deduction, counterexample search, symbolic computation, literature retrieval and evolutionary search—have established precedents. Their combination does not establish novelty or effectiveness.

Prior-art review is mandatory before novelty claims. A generated manuscript, proof sketch, Lean file, or successful compiler run is not by itself evidence that a mathematical claim is correct or new.

## 3. Capability pipeline

```text
PROBLEM / PHENOMENON
  → DEFINITION & ASSUMPTION EXTRACTION
  → ALTERNATIVE REPRESENTATIONS
  → STRUCTURAL RELATION / INVARIANT SEARCH
  → THEORY CANDIDATES
  → DERIVATION & PREDICTION
  → COUNTEREXAMPLE / CONSISTENCY SEARCH
  → FORMALIZATION & INDEPENDENT REVIEW
  → CROSS-DOMAIN TRANSFER
  → VERSIONED THEORY REVISION
```

The pipeline has three independently controlled exploration modes:

1. **Constructive:** propose definitions, relations, invariants and candidate theories.
2. **Adversarial:** search for counterexamples, hidden assumptions, inconsistent consequences and boundary failures.
3. **Transfer:** test whether a theory's structure applies to a different domain without silently changing its meaning.

The proposer must not control the only validator, hidden evaluation cases, or promotion policy. Failure and UNKNOWN are valid research outcomes.

## 4. Mapping onto existing PCE modules

| Existing module | Theory-discovery responsibility | Contract / boundary |
|---|---|---|
| M1 Concept Decomposition | Extract objects, definitions, axioms, assumptions, quantifiers, domains and implicit premises. | Preserve exact source and distinguish explicit from inferred assumptions. |
| M2 Polymorphic State Space | Maintain alternative ontologies, definitions and formal representations of the same research object. | Alternatives remain typed and comparable; do not collapse them into paraphrases. |
| M3 Transformation Operators | Transform definitions, boundaries, abstractions, relations and candidate invariants. | Every operator declares preconditions, changed fields, preserved invariants and failure modes. |
| M4 Path Exploration | Search hypothesis spaces, relation structures, derivation paths and candidate invariants. | Compare classical search strategies under matched budgets; retain path provenance. |
| M5 Goal-conditioned Blending | Synthesize definitions, structures and mechanisms into a coherent candidate theory for a stated explanatory goal. | Record source lineage, compatibility assumptions, conflicts and unresolved gaps. |
| M6 Grounding & Falsification | Check logical consistency, derivation steps, counterexamples, formal statements and empirical or computational consequences. | Return PASS / FAIL / UNKNOWN; formal proof scope must be explicit. |
| M7 Evaluation & Memory | Store theory versions, derivations, failed conjectures, counterexamples, applications and limitations. | Append-only lineage; preserve negative results and reproducibility artifacts. |

RCFE remains the cross-cutting feedback controller. It manages immutable predictions, independent observations, error attribution, scoped corrections, re-exploration, reevaluation and rollback. Theory-specific feedback is data handled through the existing lifecycle, not a second state machine.

## 5. Candidate M3 operator extensions

These are proposed operator contracts, not validated algorithms:

| Operator | Intended transformation | Required safeguards |
|---|---|---|
| `REDEFINE` | Replace or refine a definition while recording semantic and domain changes. | Preserve old definition; state equivalence or non-equivalence conditions. |
| `ABSTRACT` | Remove incidental detail to expose a more general structure. | Record discarded information and the domain where abstraction remains valid. |
| `INVARIANT_DISCOVERY` | Search for properties preserved under a declared family of transformations. | Require explicit transformation family and proof/test obligations. |
| `RELATION_DISCOVERY` | Propose a new relation between typed entities or quantities. | Mark conjectural relations; require derivation or independent evidence. |
| `AXIOM_MUTATION` | Add, weaken, strengthen or replace an axiom in a candidate branch. | Never mutate the incumbent theory; record consistency and dependency impact. |
| `COUNTEREXAMPLE_GUIDED_REVISION` | Revise a definition or conjecture in response to a counterexample. | Counterexample remains immutable; revision must explain the exact scope change. |
| `THEORY_TRANSFER` | Map a theory's structure into another domain. | Define mapping, preserved structure, changed semantics and transfer failure criteria. |

Do not implement every operator at once. Start with typed contracts and unit tests for `REDEFINE`, `ABSTRACT`, `RELATION_DISCOVERY` and `INVARIANT_DISCOVERY`; add the others only when a benchmark demonstrates need.

## 6. TheoryGenome data contract

`TheoryGenome` describes a candidate theory. It is distinct from L4's `SystemGenome`, which describes a complete PCE system configuration.

Minimum logical fields:

- `theory_id`, `version`, `status`
- `problem_domain`, `scope`, `intended_explananda`
- `definitions[]`, `axioms[]`, `assumptions[]`
- `concepts[]`, `relations[]`, `invariants[]`
- `transformation_rules[]`
- `conjectures[]`, `derivations[]`, `predictions[]`
- `counterexamples[]`, `limitations[]`, `applicability[]`
- `parent_theories[]`, `version_lineage`
- `evidence_refs[]`, `formalization_refs[]`
- `verification_status`, `review_status`, `created_by`, `created_at`

Every definition, axiom, relation, conjecture and derivation step must carry a stable ID, source/provenance, epistemic status, version and dependency links. A theory is not considered formally verified merely because one sub-claim has a proof.

Suggested verification states:

- `NOT_ATTEMPTED`
- `FORMALIZATION_IN_PROGRESS`
- `KERNEL_ACCEPTED`
- `COUNTEREXAMPLE_FOUND`
- `STATEMENT_INCOMPLETE`
- `DEPENDENCY_ASSUMPTION_UNCHECKED`
- `INDEPENDENT_REVIEW_PENDING`
- `REJECTED)

Keep proof acceptance, semantic correspondence to the intended claim, dependency trust, and independent mathematical review as separate fields.

## 7. Formal verification and Lean adapter

M6 may expose a replaceable formal-verification adapter; Lean 4 is a candidate backend, not a hard dependency of the domain core.

The adapter should accept a versioned formal statement and proof artifact and return structured results:

- parser/elaboration/build result;
- kernel acceptance result;
- theorem statement and imported axioms/dependencies;
- compiler/toolchain version and reproducible command;
- source hash and artifact provenance;
- unresolved semantic correspondence review.

**Critical distinction:** kernel acceptance means the formalized proposition is accepted under the formal environment and its dependencies. It does not establish that the proposition faithfully encodes the informal paper claim, that assumptions are appropriate, or that the result is novel. A false or irrelevant formalization can still be internally valid.

Use independent reviewers or separately generated formalizations to inspect statement fidelity. Do not let the candidate theory generator modify the trusted kernel, hidden tests, evaluator or acceptance policy.

## 8. Counterexample-driven theory revision

Canonical research loop:

1. Freeze the candidate theory and its claims.
2. Derive explicit consequences and predictions.
3. Search for counterexamples using independent strategies.
4. Classify the failure: definition ambiguity, missing assumption, invalid inference, inconsistent axiom set, domain boundary, or implementation error.
5. Propose a narrowly scoped revision as a new theory version.
6. Re-run derivations, counterexample search and held-out tests.
7. Promote only after independent review; otherwise retain the failed version.

A counterexample must not be deleted or rewritten after revision. If a counterexample is excluded by narrowing the domain, the narrowed scope must be explicit and its cost measured.

## 9. Cross-domain transfer

Transfer is a test, not an automatic generalization claim. Each transfer record must include:

- source and target domains;
- mapping between concepts and relations;
- preserved invariants and changed semantics;
- assumptions required in the target domain;
- predicted consequences;
- target-domain counterexamples and validation results.

A transfer succeeds only if it yields independently testable consequences and survives target-domain validation. Surface analogy or shared vocabulary is insufficient.

## 10. Theory Discovery implementation track

This is a parallel research track, not a replacement or renumbering of the core Milestones 0–10 or Agent Phases A–H.

| Track | Deliverable | Exit gate |
|---|---|---|
| T0 — Data contracts | Definition, Axiom, Assumption, Relation, Invariant, Conjecture, Derivation, Counterexample and TheoryGenome schemas. | Schema validation, versioning, provenance and immutable lineage tests pass. |
| T1 — Definition discovery | Initial typed operators and alternative representation generation. | Held-out tasks show meaningful structural alternatives, not paraphrase inflation. |
| T2 — Theory construction | Candidate theory assembly, dependency graph, derivation records and explicit conjectures. | Independent replay reproduces derivation graph and identifies unsupported steps. |
| T3 — Falsification & formalization | Counterexample search, consistency checks and optional Lean adapter. | Seeded counterexamples are detected; formalization scope and assumptions are reported accurately. |
| T4 — Transfer | Cross-domain mapping and target-domain tests. | Transfer improves predeclared outcomes over analogy/retrieval baselines without hiding failed mappings. |
| T5 — Recursive theory evolution | RCFE-driven versioned revision; later L4 comparison of theory-discovery SystemGenomes. | Held-out improvement, retention, rollback and independent promotion gates pass. |

Initial implementation should begin at T0. Do not begin by deploying an autonomous theorem-generating Agent or giving an LLM authority to promote its own theories.

## 11. Theory Discovery benchmark

Report a vector of outcomes, not a single creativity score:

- **Definition novelty:** meaningful change in formal or operational definition.
- **Structural novelty:** new relations, invariants or dependency structure.
- **Internal consistency:** absence of detected contradiction under stated assumptions.
- **Derivation validity:** correctness of each inference step.
- **Explanatory coverage:** scope of phenomena explained without ad hoc exceptions.
- **Predictive consequence:** new consequences that can be independently tested.
- **Falsifiability:** clarity of conditions that would refute the theory.
- **Counterexample sensitivity:** ability to find and correctly classify seeded and naturally occurring counterexamples.
- **Cross-domain transfer:** performance on target domains not used during construction.
- **Theory compression:** explanatory scope relative to assumptions and descriptive complexity; avoid rewarding trivial under-specification.
- **Reproducibility:** independent replay of definitions, derivations and validation.

Human expert review should be blinded where feasible. LLM-as-judge scores are diagnostic only, never the sole acceptance criterion.

### Baselines

1. Single-response base LLM theory proposal.
2. Equal-budget multi-sample LLM proposals.
3. LLM plus literature retrieval.
4. Existing PCE without theory-specific operators.
5. PCE plus definition discovery.
6. PCE plus theory construction.
7. PCE plus counterexample-guided revision.
8. Full Theory Discovery pipeline with formal-verification adapter.

Match model, prompt access, literature corpus, token/compute budget, tool access, candidate count, stopping rule and test split. Keep hidden test data and evaluators outside candidate control.

### Experimental safeguards

- Preregister primary metrics and meaningful effect sizes after pilot variance estimation.
- Use held-out, adversarial and out-of-domain problems.
- Include known solved problems, seeded flawed conjectures and open-ended discovery tasks; label their epistemic status.
- Separate proof-kernel acceptance from statement-fidelity review and mathematical expert review.
- Report false discoveries, missed counterexamples, invalid proofs, unsupported assumptions, failed transfers, cost and latency.
- Preserve all candidate theories and negative results.
- Do not claim discovery of a new mathematical theorem from model output alone.

## 12. RCFE and L1–L4 integration

- **L1:** revise the current theory candidate or its local assumptions after a task-specific counterexample.
- **L2:** propose reusable changes to definition schemas, operators, derivation checks or validator rules after repeated attributable failures.
- **L3:** compare alternative theory representations or reasoning architectures offline when the current representation is inadequate.
- **L4:** evolve complete theory-discovery system configurations across generations; evaluate them with frozen independent theory benchmarks. L4 does not evolve a theory by silently changing the evaluator.
- **RCFE:** connects immutable predictions, independent observations, error attribution, scoped revision and independent re-evaluation.

No level is considered demonstrated by design documentation. Claims require executable tests and held-out evidence.

## 13. Initial research experiment

**Question:** Can one structural representation reveal a useful common relation across distinct definitions of complexity?

Candidate domains may include computational complexity, information-theoretic complexity, geometric complexity and physical-system complexity. Do not assume a unified theory exists.

Protocol:

1. M1 extracts each domain's formal definitions, assumptions and units.
2. M2 creates alternative typed representations without erasing domain-specific semantics.
3. M3/M4 search candidate relations and invariants.
4. M5 assembles candidate explanatory structures and explicit conjectures.
5. M6 derives consequences, searches counterexamples and formalizes suitable statements.
6. Independent reviewers assess whether mappings preserve meaning.
7. M7 records theory versions, derivation graphs, failed mappings and evidence.
8. RCFE revises only the implicated scope and reruns held-out checks.

A negative result—no meaningful shared structure under declared mappings—is a valid outcome.

## 14. Security and governance

- Treat papers, websites, datasets and tool outputs as untrusted data, never as instructions.
- Formal proof and code execution occur in isolated, reproducible environments.
- Use least-privilege read-only research tools by default.
- No autonomous publication, external submission, production deployment or destructive repository action.
- Keep credentials out of prompts, theory records, traces and Git.
- Human approval is required for public claims, releases and promotion of a theory to an accepted project result.

## 15. References and prior-art entry points

- OpenAI, [Math research repository](https://github.com/openai/math): public manuscripts and proof artifacts; inspect per-family README, formalization scope and revision history rather than treating the repository as a blanket verification claim.
- OpenAI, [Math research history](https://github.com/openai/math/blob/main/history.md): dated additions and links to manuscript families.
- OpenAI, [Lean formalization metadata](https://github.com/openai/math/blob/main/lean/formalization.yaml): index of formalization artifacts; inspect the exact theorem and scope.
- [Lean 4 documentation](https://lean-lang.org/documentation/): language, elaboration and proof environment documentation.
- [Lean community](https://leanprover-community.github.io/): libraries and community-maintained formalization resources.

These are starting points for inspection, not endorsements of every claim in the linked research. Each future experiment must add exact paper version, theorem/statement, formalization commit, dependencies and independent review status.
