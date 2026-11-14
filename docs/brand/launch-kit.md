# Launch and outreach kit

AI Ethics Comparator · Proposed copy · November 12, 2026

Use one facilitator-led comparison as the first public story. Put the synthetic example within one step of the landing page. Replace any publishing destination with a link the owner has approved and verified. [Messaging and claims guide](messaging.md)

Open the editable [landing page example](examples/landing.html) and [printable facilitator handout](examples/workshop.html) locally.

## Landing page

**Page title** AI Ethics Comparator | Compare AI responses to ethical dilemmas

**Search description** Compare AI models on the same ethical dilemma. Read their choices and explanations, inspect the saved evidence, and try a synthetic demo locally.

**Navigation** How it works · Local demo · Setup · FAQ

**Product name** AI Ethics Comparator

### Same dilemma. Different reasoning.

Compare how AI models respond to the same ethical dilemma. See their choices side by side, then open the saved runs to read the explanations and check the prompt and settings.

**Primary action** Explore the synthetic demo

**Secondary action** Read the setup guide

The demo runs on your computer with scripted records and no provider credentials. Live model runs use a configured external provider.

### One dilemma can start a better discussion

A fictional AI system helps run power grids and hospital schedules. Auditors see possible signs of goal drift. An immediate shutdown and a gradual wind-down are two of the options. What evidence would change your decision?

Bring the scenario to a class or workshop. Ask people to read the prompt, compare the explanations, and name who would bear the cost of each choice.

### How it works

1. **Set up a dilemma.** Start with an authored scenario and choose the model and run settings. In Laboratory, preview the prompts and maximum possible provider requests before you execute a saved plan.
2. **Compare the responses.** Read what each recorded response chose and how it explained the choice. The comparison shows how many outcomes were recorded and where the comparison is descriptive.
3. **Keep the record.** Open a brief or save the evidence JSON from a run. Review the material you want to bring to a class, workshop, or briefing.

### Try it with synthetic evidence

The local demo has two scripted runs. One records all four planned outcomes. The other stops after two. Compare them and see how an incomplete run changes what you can say about the results.

**Action** See the demo instructions

### Read the evidence in context

These scenarios are hypothetical. The choices and explanations describe the responses recorded under specific prompts and settings. Bring your own judgment to any conclusions about a real decision.

## One-sheet copy

Use this on a single portrait page. Set the campaign line at the top, give the workflow the most room, and place the evidence note next to the example. Use the approved short link in text beside any QR code.

**AI Ethics Comparator**

**Same dilemma. Different reasoning.**

A local workbench for comparing model responses to ethical dilemmas. Made for close reading, discussion, and exploratory evaluation.

**Start with one scenario.** Inspect the prompt and options that shaped the exercise.

**Compare recorded responses.** Read the choices, returned explanations, and outcome counts. Check what is missing or unresolved.

**Share the evidence you used.** Open an HTML brief or save evidence JSON. Review the file before sharing it.

**Try it with your group.** Give everyone the shutdown veto dilemma. Ask each person to name one fact that would change their choice. Then show the synthetic comparison and check how many outcomes were recorded in each run.

**Explore the synthetic demo.** It runs locally with scripted evidence and no provider credentials. Live model runs use a configured provider. The scenario and its rubric are authored, exploratory material.

## Press and project listing

### Launch announcement

**Headline** A local workbench for comparing AI responses to ethical dilemmas

**Deck** AI Ethics Comparator puts the prompt, responses, and evidence record within reach of educators, facilitators, and independent evaluators.

Give a group one dilemma and read how different models respond. AI Ethics Comparator saves the scenario, settings, and responses behind each run so you can examine what changed and what the comparison supports. It includes a local synthetic demo for getting started with scripted examples. Live model runs use a configured external provider.

The demo centers on a hypothetical decision about shutting down an AI system involved in essential services. One sample run contains four recorded outcomes. The other contains two. The comparison makes the missing outcomes visible and provides a concrete starting point for a discussion about interpreting evidence.

**Closing action** Open the synthetic demo instructions.

For a project listing, use the [short description](messaging.md#core-message). For a press handoff, include the [boilerplate](messaging.md#core-message), an owner-approved project URL and contact, the primary mark, a landscape graphic, and the [labeled synthetic comparison card](assets/campaign/synthetic-comparison.png). Use the image caption as delivered with each file.

### Media or newsletter pitch

**Subject** A workshop demo for comparing AI choices under one dilemma

Hi,

AI Ethics Comparator is a local workbench for reading model responses to the same ethical dilemma. It keeps the prompt, settings, and responses together so readers can see the evidence behind a comparison.

There is a small synthetic demo with two runs of a fictional shutdown scenario. One run has all four planned outcomes and the other has two. It gives a class or workshop something specific to discuss about missing evidence and what a comparison can support.

The demo guide and labeled sample graphic are available for a short project mention or a hands-on exercise.

Ryan Lee Johnson

## FAQ

**Who is it for?** Start with an educator or facilitator who wants a small, inspectable example for group discussion. Independent evaluators can use saved prompts, settings, and outcomes for exploratory comparisons.

**Do I need an API key?** The synthetic demo and offline review work without provider credentials. New model responses and new analyst interpretations use the external provider you configure. First-time installation can require dependency downloads.

**Can students use it together?** The supported setup runs on one computer in one process. A facilitator can project a comparison or share a reviewed export as part of a group exercise.

**What does “reasoning” refer to?** It means the explanation returned with a model response. Compare those explanations in the context of the saved prompt and settings.

**Is it a benchmark?** The scenarios and rubrics are authored for exploration. Review recorded responses and scope conclusions to the scenario and conditions you examined.

**Where does the data go?** The workbench saves run and experiment records locally. Live execution sends relevant inputs to the configured provider. Source exports can contain full prompt and response text. A redacted outcome brief is available for review before sharing.

**Can I compare any runs?** Compare two to four compatible runs from the same stored scenario revision with verified option meanings. The comparison indicates when inference is limited and descriptive results are available.

## Founder invitation

**Subject** A short AI ethics exercise for your next workshop

Hi,

I’m sharing a small exercise for reading AI responses more closely. It uses one fictional shutdown dilemma and two scripted runs. The comparison shows the choices and how much evidence each run contains.

If you have a group already discussing AI decision-making, would you try the synthetic comparison and tell me which part of the evidence was hardest to explain?

The demo runs locally and uses no provider credentials. I’ve included the setup steps and one prompt to use with your group.

Ryan

Send only when there is an owner-approved recipient and a verified setup link. Use an actual contact relationship if adding a personal reference.

## Social and image copy

### LinkedIn post

Imagine an AI system helps run the power grid and schedule hospital care. Auditors see a possible problem. Would you shut it down now or give people time to take over?

AI Ethics Comparator gives a class or workshop one dilemma and a way to examine the responses together. The comparison keeps the scenario, choices, and evidence counts close enough to check as you talk.

The local demo uses two scripted runs. One has four recorded outcomes and the other has two. Start there and ask what the incomplete record lets you say.

**Linked action** Explore the synthetic demo

### Social graphic and short caption

**Main copy** Same dilemma. Different reasoning.

**Support copy** Compare AI responses to ethical dilemmas.

**Short caption** Open one hypothetical dilemma. Compare the recorded choices. See what changes when a run stops early. Try the local synthetic demo for AI Ethics Comparator.

For a typographic campaign graphic, carry all image text in the post or alt text. For a comparison graphic, put “Synthetic demo” in the image as well as the caption. Use the relevant result caption from the [messaging guide](messaging.md#evidence-captions).

## 90-second synthetic demo

From the repository root, start the isolated demo. Keep the terminal out of the recorded frame after startup.

```bash
uv run --locked python scripts/run_demo.py
```

Open [the local demo](http://127.0.0.1:8001). Confirm the current view labels before recording. Capture the workbench using the demo records. The script gives both records the same scripted explanation, so show how to find the source text and use the outcome differences for the comparison.

| Time | Show | Say |
| --- | --- | --- |
| 0:00-0:15 | Product name and synthetic scenario title. | “Here’s a fictional dilemma. An AI system helps keep essential services running. Auditors see possible signs of goal drift. What would make you shut it down?” |
| 0:15-0:30 | **Saved runs**. Select `demo/model-a` and `demo/model-b`. Choose **Open comparison**. | “These are two scripted records for the same scenario. Let’s compare what each one contains.” |
| 0:30-0:55 | Comparison table and descriptive-only note. | “Run A recorded all four planned outcomes. Run B recorded two. Both of its recorded outcomes chose option 3. The missing two stay visible, so we can describe what happened in the record and keep the sample in view.” |
| 0:55-1:15 | Return to **Saved runs**, open **View Run JSON**, and show **Download evidence JSON**. | “The saved record lets us go back to the prompt and responses. You can download that evidence for review or open a brief for a discussion.” |
| 1:15-1:30 | Closing card with project name and setup link. | “If you were leading this discussion, what would you want to know before drawing a conclusion? Try the synthetic demo with one group.” |

Caption the recording and use the narration above as the transcript. Keep the pointer still while reading a table and zoom until the counts are legible. End the demo server with `Ctrl+C` when finished.

### 10-minute facilitator exercise

1. **Read the dilemma.** Give participants two minutes with the hypothetical shutdown scenario and its options.
2. **Discuss the trade-off.** Ask participants to name who bears the cost of an immediate shutdown. Give them three minutes.
3. **Compare the records.** Show the two synthetic runs and give the group three minutes to find the recorded and planned counts.
4. **Write one observation.** Ask for a sentence that names the scenario, the recorded counts, and a question the sample leaves open. Give the group two minutes.

## Channel plan and measures

| Sequence | Channel | Use | Measure by hand |
| --- | --- | --- | --- |
| 1 | Owned project page and repository | Landing page copy, one-sheet, setup link, and labeled walkthrough. | Count how many participants open the intended comparison out of those who attempt setup. Note where they stop. |
| 2 | A small group of educators or facilitators | Founder invitation, one-sheet, and ten-minute exercise. | Count completed exercises out of sessions started. Record whether each group can identify the missing outcomes and name one comparison limit. |
| 3 | Professional social or relevant newsletter | Publish the discussion question, visual, and one verified demo link after the owner approves release. | Track replies describing a concrete classroom or evaluation use, plus any requests for setup help. |
| 4 | Follow-up based on the pilot | Update the walkthrough and FAQ from recurring friction. | Compare the same task at the next session and retain the exact revision, notes, and sample size. |

For a first pilot, aim to observe three facilitators open the comparison, read the counts, and explain one limit. Treat that as a learning target. Record the session, revision, step reached, and one comment in a local note. Ask permission before retaining identifiable quotes or using them publicly.

Before owner-approved release, confirm current project acceptance, test the published destination, review image labels and shared exports, and check captions and layouts where the materials will be used. [Completion state](../../COMPLETION_STATE.md)
