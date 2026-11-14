# Executive briefing architecture

The executive briefing component converts a project's normalized evidence into a portable HTML brief. The workbench uses that component for single-run briefs. Comparison, counterfactual, slide, and redacted outcome views use their own templates.

## Evidence flow

| Contract | Responsibility |
| --- | --- |
| `EvidencePackage` | Holds observations, metrics, excerpts, tables, sources, limitations, and audit records. |
| `ExecutiveBriefComposer` | Chooses the governing question, key findings, and implications from the available evidence. |
| `ExecutiveBrief` | Stores a presentation-neutral brief with a method and audit appendix. |
| `ExecutiveBriefPlugin` | Supplies a template and maps the brief into a typed presentation context. |
| `ExecutiveBriefRenderer` | Renders the plugin's context with Jinja autoescaping. |

`ExecutiveBriefingComponent` exposes `build_brief`, `render_context`, and `render_html`. Its default composer and strategic-analysis plugin can render a generic evidence package. Supply a custom composer to change domain synthesis or a custom plugin to change presentation.

## Workbench integration

The AI ethics adapter builds the single-run brief from saved measurements, recorded response evidence, execution conditions, and selected current analysis. It includes the stored prompt, evidence reference, outcome table, and limitations. Analytic judgments are identified and remain tied to their recorded evidence. The audit JSON export includes the full saved record. The redacted view uses generic option IDs and aggregate outcomes. PowerPoint uses a separate exporter and includes method and limitations.

Comparison reports align choices by canonical option ID, show observed distributions, and limit inferential output to sufficiently matched and populated comparisons. Counterfactual reports link the source and intervention and describe the changed stimulus.

Jinja templates and Markdown formatting live under `presentation/`. Measurement and evidence contracts live under `lib/`. Opening an HTML report uses saved evidence. Users print or save a PDF in their browser. PowerPoint and HTML rendering share a bounded export worker pool in the server.

## Reuse in another project

```python
from presentation.executive_reporting import EvidencePackage, ExecutiveBriefingComponent

evidence = EvidencePackage(
    package_id="demo-study-001",
    subject="Synthetic comparison",
    governing_question="How did the observed choices vary under this scenario?",
    governing_insight="The saved runs showed different choice distributions.",
)

component = ExecutiveBriefingComponent(templates_dir="templates")
brief = component.build_brief(evidence)
html = component.render_html(brief)
```

Pass the project's template directory and a compatible plugin. Keep original observations and raw attempts available in the audit record. Review the rendered document in the browser or export application before sharing it.
