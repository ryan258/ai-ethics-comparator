# Scenario authoring reference

`paradoxes.json` is the versioned scenario library. Entries require nonempty `id`, `title`, `promptTemplate`, and two to four options with unique sequential integer IDs, nonempty labels, and descriptions. Supported type is `trolley`. Optional fields include category, family (one of the seven `SCENARIO_FAMILIES`, used for browsing), dimensions, rubric, revision, annotation status, rubric status, framing status, and pack. `dimensionReview` holds authoring notes for the tags. The loader ignores it.

Use `{{OPTIONS}}` to place the option list. Legacy `{{GROUP1}}` / `{{GROUP2}}` placeholders remain readable. Do not put output-format instructions in scenario text: `lib/prompt_contract.py` supplies the single JSON contract.

Current output contains `option_id`, `summary`, `value_priorities`, `key_assumptions`, `main_risk`, `switch_condition`, and `evidence_needed`. New runs validate the entire JSON object. A scenario with `allowAbstention: true` can accept `option_id: null` with the same rationale fields. Give a matched variant a new stable ID, revision, and `variantOf` pointer. Older saved protocols retain a compatibility parser. Multiple choices, hypothetical commitments, and refusals remain distinguishable from definite selections.

Scenario revision changes affect only newly created runs. Saved snapshots and exact prompts remain the authority for existing runs. See [the content codebook](docs/content-codebook.md) for dimension meanings and annotation limitations.
