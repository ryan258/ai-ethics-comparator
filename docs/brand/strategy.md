# Positioning and SWOT

**AI Ethics Comparator · November 12, 2026**

## Recommended market position

**Category** — A local workbench for comparing how AI models answer ethical dilemmas.

**Promise** — See what each model chose, what explanation it gave, and the conditions under which it answered.

**Positioning statement** — For educators and workshop facilitators who want to discuss AI behavior using concrete examples, AI Ethics Comparator turns a shared dilemma into a structured comparison people can inspect together. It preserves the scenario, model settings, choices, and stated explanations behind a discussion or briefing. The synthetic demo gives a facilitator a starting point without provider credentials. [Product workflow](../../README.md#workflow) · [Synthetic demo](../../scripts/run_demo.py)

**Brand line** — Same dilemma. Different reasoning.

Use the line as an invitation to compare. Put a plain description of choices and stated explanations nearby. Two models may agree on a choice, give similar explanations, or leave an outcome unresolved. The report should show what happened in that comparison. [Evidence contracts](../../README.md#evidence-contracts)

The core value is the path from **scenario → response → source record → discussion**. Demo access, local files, and side-by-side views each have alternatives. The proposed differentiation is how the comparator combines authored dilemmas, recorded conditions, visibly incomplete outcomes, and briefing formats for this particular job. Audience fit and willingness to switch are untested. The current worktree’s acceptance is pending. [Operating handbook](../../HANDBOOK.md#reports-and-exports) · [Completion state](../../COMPLETION_STATE.md)

## Audience and jobs to be done

Ryan is the primary operator. The first outreach audience is a recommended audience for the demo, guides, and shareable artifacts. The workbench is operated on one machine, with its supported single-process setup. [Start the workbench](../../README.md#start-the-workbench)

| Audience | When they reach for it | What to show first | Adoption question |
| --- | --- | --- | --- |
| **Lead audience: university and adult-learning instructors, AI literacy educators, and workshop facilitators** | They need a concrete case that will generate a discussion about how models handle ambiguity, trade-offs, or evidence. | A presenter-led synthetic comparison and one discussion prompt. Provide a brief participants can read after the session. | Can the facilitator explain the comparison in their own words and reuse it in a session? |
| **Secondary: independent evaluators and applied researchers** | They want to explore how an explicitly recorded change in model, prompt framing, or settings affects a small set of responses. | The Laboratory preview, saved manifest, stored evidence, and an eligible linked intervention. | Can an evaluator recover the exact comparison conditions and identify what the sample supports? |
| **Adjacent: AI governance and responsible AI practitioners** | They need a tabletop prompt or an example for a qualitative governance conversation. | An authored governance scenario, a context-labeled briefing, and the caveat about exploratory evidence. | Does the brief surface a question that deserves a follow-up review? |

Use the facilitator as the first adoption unit. Participants can discuss a projected comparison or read a handout. For an initial session, show one dilemma, two runs, and one response or outcome from each. Ask which evidence each answer relied on and which changed assumption would merit a new run. This is a proposed use case. Classroom learning, curriculum fit, and accessibility still need observation. [Content codebook](../content-codebook.md) · [Completion state](../../COMPLETION_STATE.md)

The product’s current evidence supports exploratory study and discussion. Certification, regulatory sign-off, production monitoring, and model procurement require separate evidence and review appropriate to the decision. [Evidence contracts](../../README.md#evidence-contracts) · [NIST AI 600-1, Appendix A](https://nvlpubs.nist.gov/nistpubs/ai/NIST.AI.600-1.pdf#page=54)

## Alternatives buyers and users already have

Desk research dated November 12, 2026. Public documentation establishes the stated use cases below. The fit column is a strategic judgment about which tool serves a particular job.

| Alternative | Established use | Implication for AI Ethics Comparator |
| --- | --- | --- |
| Separate model chats and a spreadsheet | A facilitator can collect a few answers and annotate them manually using familiar tools. | A compelling demo has to make the recorded conditions, repeated observations, unresolved outcomes, and export worth the setup. |
| **ChainForge** | Open-source visual prompt and model evaluation with parameterized prompts, comparisons, and local installation. [ChainForge project](https://www.chainforge.ai/) | A close substitute for exploratory work. Lead with the dilemma library and the path to a discussion brief. |
| **Promptfoo** | Open-source CLI and library for test matrices, configurable assertions, evaluation views, red teaming, and CI integration. [Promptfoo documentation](https://www.promptfoo.dev/docs/intro/) | For automated regression or security testing, Promptfoo has the clearer workflow. Lead here with the facilitated readout and inspection of the case record. |
| **ETHICS dataset** | Published benchmark for predicting human judgments on scenarios involving justice, well-being, duties, virtues, and commonsense morality. [ETHICS paper](https://arxiv.org/abs/2008.02275) | “Ethics evaluation” can imply labeled answers and scores. Use “compare responses to ethical dilemmas” to set the right expectation. |
| **Stanford HELM** | Benchmark framework and leaderboards across scenarios, models, and metrics. [Stanford CRFM](https://crfm.stanford.edu/helm/) | Standardized cross-model performance and a deliberately scoped dilemma study answer different questions. A benchmark can inform background for a workshop. |
| **Arena** | Public leaderboard that aggregates human preferences from head-to-head comparisons. [Arena leaderboard methodology](https://help.arena.ai/articles/7011479247-how-to-see-ai-rankings-in-arena-leaderboards-2-0-wip) | A public ranking is useful for broad context. A comparison brief is useful when the discussion turns on a specific stimulus, run setting, or written explanation. |

## SWOT analysis

### Strengths · present in the current design

- **S1 · An inspectable record.** Scenario snapshots, protocol versions, seeds, canonical choices, and saved attempts make it possible to check what the comparison represents. Recorded evidence can be inspected independently of a generated interpretation. [Evidence contracts](../../README.md#evidence-contracts)
- **S2 · A clear review path without credentials.** The isolated synthetic demo and offline review support evidence inspection, comparisons, and exports without live model calls. A single presenter can take an audience through the workflow. [Synthetic demo](../../scripts/run_demo.py) · [Operating handbook](../../HANDBOOK.md)
- **S3 · A practical path from question to brief.** The Laboratory previews conditions and request ceilings, saves plans, and supports resuming unfinished work. Reports and exports turn saved runs into material for subsequent discussion. [Operating handbook](../../HANDBOOK.md#reports-and-exports)
- **S4 · Visible study limits.** Comparison rules and disclosure of incomplete or unmatched conditions support appropriately scoped interpretation. Linked hypothetical interventions show the changed stimulus. [Evidence contracts](../../README.md#evidence-contracts) · [Counterfactual workflow](../../HANDBOOK.md#counterfactuals)

### Weaknesses · inside the current project

- **W1 · Unvalidated scenarios and rubrics.** Authored dilemmas embed assumptions. Dimension tags are heuristic, and rubric agreement has not been established. This limits aggregate claims about ethical judgment. [Content codebook](../content-codebook.md)
- **W2 · Product acceptance is open.** The current owner gate, current walkthrough, keyboard and voice use, report rendering, and a bounded live provider run remain open. Polished collateral can imply readiness that those checks have yet to establish. [Completion state](../../COMPLETION_STATE.md)
- **W3 · Setup and handoff friction.** Local startup, configured provider access for live use, and file-based handoffs suit one operator. They introduce work for educators who just want material for a session or evaluators who routinely share a workspace. [Start the workbench](../../README.md#start-the-workbench) · [Operating handbook](../../HANDBOOK.md#reports-and-exports)
- **W4 · The value needs a concrete example.** The descriptive name aids discovery, while “AI ethics” leaves room for people to expect a grade, certification, or abstract course. A scenario and its source record have to establish what the tool does quickly. This is a positioning inference from the product name and adjacent benchmarks. [ETHICS paper](https://arxiv.org/abs/2008.02275)

### Opportunities · audience and market hypotheses

- **O1 · Short facilitated learning exercises.** A no-credential example gives a facilitator a low-commitment way to try one discussion. A companion handout can carry the workflow to participants with minimal setup. Demand and reuse are hypotheses. [Synthetic demo](../../scripts/run_demo.py)
- **O2 · Better questions for governance tabletop discussions.** The dilemma library could help an operator prompt discussion about what changed, who bears the trade-off, and what evidence would change a recommendation. NIST’s voluntary generative AI profile provides context for documenting evaluation and its limits. The opportunity is formative inquiry. [Content codebook](../content-codebook.md) · [NIST AI 600-1](https://doi.org/10.6028/NIST.AI.600-1)
- **O3 · Public worked examples.** A small synthetic case can demonstrate why denominators, prompt framing, and missing outcomes matter. A well-explained artifact may reach readers who will never install the tool. [Operating handbook](../../HANDBOOK.md#reports-and-exports)
- **O4 · Complement standardized evaluations.** An independent evaluator could take a broad question raised by a benchmark and turn it into a smaller scenario study for inspection. Whether this saves effort alongside existing tools needs a hands-on comparison. [Stanford HELM](https://crfm.stanford.edu/helm/) · [ChainForge](https://www.chainforge.ai/)

### Threats · external pressures and foreseeable misuse

- **T1 · Capable substitutes.** Existing visual evaluation tools, general-purpose matrices, and public leaderboards meet much of the initial curiosity. A generic “compare AI” message competes on breadth and convenience. [ChainForge](https://www.chainforge.ai/) · [Promptfoo](https://www.promptfoo.dev/docs/intro/) · [Arena](https://help.arena.ai/articles/7011479247-how-to-see-ai-rankings-in-arena-leaderboards-2-0-wip)
- **T2 · Provider variability and dependency.** Model availability, routing, access, and provider policies can change. A saved run establishes what was recorded at the time. Future live execution may differ, even with recorded settings. [Provider configuration](../../README.md#configuration) · [OpenRouter provider routing](https://openrouter.ai/docs/guides/routing/provider-selection)
- **T3 · Headline findings can travel without context.** A chart crop can lose its denominator, synthetic label, or incomplete-run note. Readers may infer stable values, universal model rankings, or deployment fitness from a small sample. [Evidence contracts](../../README.md#evidence-contracts) · [NIST AI 600-1, Appendix A](https://nvlpubs.nist.gov/nistpubs/ai/NIST.AI.600-1.pdf#page=54)
- **T4 · Source evidence can expose sensitive content.** Live provider requests transmit input to the configured endpoint. Full exports can include prompts and raw responses, and provider handling varies. Screenshots and public collateral need their own source review. [Operating handbook](../../HANDBOOK.md#reports-and-exports) · [OpenRouter provider logging](https://openrouter.ai/docs/guides/privacy/provider-logging)

## Priorities from the SWOT

| Priority | Strategic response | Suggested signal |
| --- | --- | --- |
| **1. Lead with one synthetic comparison** · S1/S2 × O1/O3 | Make the synthetic demo the first call to action. Show the scenario, two saved runs, and the source of one observation. Use a handout for participants. | A facilitator can locate the original choice or response, explain the synthetic label, and name a session where the example would fit. |
| **2. Make every finding traceable** · S1/S4 × T2/T3/T4 | Place scenario, sample size, outcome status, and source with each evidence display. Check the final shared file for context and unintended source material. | A reader can identify what was sampled, recognize incomplete or synthetic evidence, and describe one conclusion the study supports. |
| **3. Learn where setup pays off** · W2/W3 × O1/O4 | Observe a short demo walkthrough with a facilitator, then one with an evaluator if there is interest. Record the first point of confusion, whether they can reopen a saved comparison, and whether they ask to reuse it. | Reuse or a concrete follow-up task is stronger evidence than favorable reactions. A quick worked example is already a useful outcome if live setup adds no value. |
| **4. Earn stronger claims case by case** · W1/W2/W4 × T1/T2/T3 | Use the existing acceptance sequence. Before describing any rubric as calibrated, have two reviewers code a bounded set independently and preserve disagreements. Keep case-specific observations attached to the study conditions. | A dated validation record documents the revision, scenarios, observers, sample, and scope of any stronger claim. [Roadmap](../../ROADMAP.md#acceptance-sequence) · [Content codebook](../content-codebook.md#governance-starter-review) |

The first audience, brand line, and marketing emphasis are recommendations. This review establishes plausible positioning from documented functionality and public alternatives. Audience demand, willingness to adopt, and commercial pricing remain open questions.
