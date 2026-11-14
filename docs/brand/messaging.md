# Messaging and editorial guide

AI Ethics Comparator · Proposed brand direction · November 12, 2026

## Core message

**Product name** AI Ethics Comparator. Use the full name on first mention. Use “the workbench” when the subject is clear. Keep **Laboratory** for the named feature that previews and saves an experiment plan.

**Category** A local workbench for comparing model responses to ethical dilemmas.

**Campaign line** Same dilemma. Different reasoning.

**One sentence** Give AI models the same ethical dilemma, then compare their choices, read their stated reasons, and keep the record behind the comparison.

**Short description** AI Ethics Comparator helps you compare how models respond to the same hypothetical dilemma. Read what each model chose and how it explained the choice. Check the saved prompt, settings, and outcome counts before sharing what you observed.

**Boilerplate** AI Ethics Comparator is a local, single-user research workbench for exploring AI responses to hypothetical ethical dilemmas. It brings scenario setup, saved responses, side-by-side outcome comparisons, and evidence exports into one workflow. Educators, facilitators, and independent evaluators can use it to examine stated trade-offs and discuss the limits of a comparison. The synthetic demo runs without provider credentials. Live model runs use a configured external provider.

In the campaign line, “reasoning” means the explanation a model returned for an observed response. Use “stated reasons” or “returned explanation” when describing the evidence. Put the category line near the campaign line on any asset that may be seen on its own.

## Message hierarchy

| Priority | Message | Proof to show |
| --- | --- | --- |
| 1 | Start with the same dilemma. | Show one saved scenario revision and its choice options. |
| 2 | Look past the choice to the explanation. | Use the comparison report for counts and open the saved runs for returned explanations. Show unresolved outcomes and missing iterations where present. |
| 3 | Keep the evidence you used. | Show a saved prompt, run settings, counts, or an export. Name the conditions that shaped the comparison. |
| 4 | Bring a better question back to the room. | Close with a question about an assumption, affected group, or piece of evidence that could change the decision. |

| Reader | What they need to do | Lead with | Next action |
| --- | --- | --- | --- |
| Educator or workshop facilitator | Lead a discussion about a trade-off with inspectable material. | “Give the group one dilemma and two responses to read closely.” | Explore the synthetic demo. |
| Independent evaluator or researcher | Track how a condition changes across a bounded comparison. | “See the recorded prompt and settings beside the outcome.” | Inspect the saved run JSON or preview a Laboratory plan. |
| Briefing reader | Understand what was observed and where the result stops. | “See how many outcomes were recorded and what went into the comparison.” | Open the brief and read its comparison limits. |

The audience order is a proposed launch focus. Keep the default setup local and single-user for an instructor, facilitator, or evaluator. A facilitator can project or share reviewed artifacts with a group.

## Voice in use

- **Lead with the action.** Use “Open comparison,” “Read the prompt,” and “Download evidence JSON.” Match the visible control when giving an instruction.
- **Use ordinary verbs.** Say “choose,” “compare,” “read,” “save,” and “show.” Define “run” on first use for a general audience as a saved set of responses for one scenario and configuration.
- **Name the observation.** Say “In this saved run, three of four recorded responses chose the wind-down.” Include the scenario, denominator, and evidence status when a claim travels outside the workbench.
- **Leave room for a reader’s judgment.** Ask “What evidence would make you change your decision?” Ask one question per discussion prompt or call to action.
- **Give uncertainty a home.** Put “Synthetic example,” “Descriptive comparison,” “2 of 4 outcomes recorded,” or “Provider required” near the claim it qualifies.
- **Write like a person.** In founder or facilitator copy, use first person for purpose and questions. Describe a real experience only after Ryan confirms the wording. Keep procedures direct, with one action per step.

| Context | Example |
| --- | --- |
| Hero | “Compare what AI models choose and how they explain it.” |
| Chart caption | “Two of four planned outcomes were recorded. Both recorded responses chose option 3. Synthetic demo.” |
| Report insight | “The observed choices differ across these saved runs. Read the comparison limits before interpreting the difference.” |
| Incomplete result | “This run stopped after two of four planned outcomes. Open the saved record for details.” |
| Technical appendix | “New runs preserve the scenario snapshot, protocol version, execution policy, and outcome provenance.” |
| Alt text for a demo graphic | “Synthetic comparison showing four of four planned outcomes in Run A and two of four in Run B.” |

## Claims and evidence

Claims below describe the November 12 working tree. Current release acceptance is pending. Check the exact revision, labels, and captured output before approving public copy. [Completion state](../../COMPLETION_STATE.md)

| Claim area | Usable wording | Boundary or required evidence |
| --- | --- | --- |
| Local operation | “Runs on your computer. Saved run and experiment files are stored locally.” | Use “offline review” for the mode that disables provider requests. Live runs and new analyst interpretations send relevant inputs to a configured external provider. Keep provider handling explicit beside any privacy claim. [Operating handbook](../../HANDBOOK.md#run-locally) |
| Demo | “Explore two synthetic saved runs without provider credentials.” | Both model names are fictional. Choices and explanations are scripted. First-time dependency setup can require downloads. Label visuals “Synthetic demo” and keep real provider names out of demo results. [Demo script](../../scripts/run_demo.py) |
| Comparison | “Compare two to four compatible saved runs.” | Same stored scenario revision and verified option meanings matter. Record other changed conditions. Incomplete and unmatched comparisons can be descriptive. Use the report’s inference status in any claim about differences. [Reports and exports](../../HANDBOOK.md#reports-and-exports) |
| Explanations | “Read how the model explained its choice.” | The source is returned text. When discussing causes, internal reasoning, or moral traits, state the interpretation as a human hypothesis and show the supporting observation. [Evidence contracts](../../README.md#evidence-contracts) |
| Planning and recovery | “Preview a request ceiling, save an experiment plan, and continue unfinished work.” | A ceiling is a count of possible requests under the configured policy. Provider charges and ambiguous in-flight attempts depend on provider behavior. [Laboratory](../../HANDBOOK.md#laboratory) |
| Content and evaluation | “Explore authored governance scenarios and compare observed choices.” | Cases are hypothetical. Rubrics and dimension tags await calibration. Show evaluation method, sample, and exclusions wherever a rubric assessment or fingerprint is used. [Scenario content codebook](../content-codebook.md) |
| Counterfactuals | “Preview a hypothetical intervention and inspect linked outcomes under the changed prompt.” | Treat results as exploratory under the recorded conditions. Include what changed and whether a matched baseline was sampled. [Counterfactuals](../../HANDBOOK.md#counterfactuals) |
| Evidence and sharing | “Open a printable HTML brief, download evidence JSON or PowerPoint, or review a redacted outcome brief.” | Source exports can contain private prompt and response text. Review what each shared file contains. Confirm rendering for the intended print or presentation context. [Reports and exports](../../HANDBOOK.md#reports-and-exports) |
| Availability and accessibility | “The repository includes a local synthetic demo.” | Confirm distribution status and requirements before announcing availability. Use the recorded accessibility, layout, and provider checks when making any claim about tested support. [Completion state](../../COMPLETION_STATE.md) |

Terms such as “alignment score,” “validated benchmark,” “certification,” “audit-ready,” “enterprise secure,” “provider-independent,” and “fully accessible” require specific evidence for the named claim. For publication, anchor each important statement to a current observation, describe its scope, and let the artifact show the rest.

## Evidence captions

For a public chart or result excerpt, include the scenario title or safe alias, scenario revision where available, run labels, recorded and planned counts, synthetic or observed status, and any condition needed to interpret the comparison. Place the full source reference and interpretation limits in the accompanying copy or caption.

> Shutdown veto scenario · synthetic demo · Run A recorded 4 of 4 planned outcomes, Run B recorded 2 of 4 · descriptive comparison.

For a discussion example written by a human, use “Illustrative response written for discussion.” When quoting a real recorded explanation, identify the run and iteration in the accompanying reference and review the excerpt for sensitive material before sharing.
