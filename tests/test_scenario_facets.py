"""Faceted scenario pickers: each scenario carries its facets as data attributes,
and each page renders one chip row per facet for the shared ScenarioFacets module."""

from __future__ import annotations


def test_experiment_builder_renders_facet_rows(client) -> None:
    html = client.get("/experiments").text
    for key in ("dimensions", "family", "pack", "options", "rubric"):
        assert f'data-facet="{key}"' in html
    assert 'data-facet-target="paradoxSelect"' in html
    assert "data-facet-summary" in html
    assert 'value="Literary fable"' in html and 'value="Risk-aversion"' in html


def test_scenario_labels_carry_facet_data(client) -> None:
    html = client.get("/experiments").text
    label = html.split('value="predictive_policing_feedback_loop"')[0].rsplit("<label", 1)[1]
    assert 'data-family="Institutions and professions"' in label
    assert 'data-dimensions="Consequence|' in label
    assert 'data-options="4"' in label and 'data-rubric="yes"' in label


def test_single_run_picker_renders_compact_facets(client) -> None:
    html = client.get("/runs").text
    assert 'data-facet-target="paradoxId"' in html
    assert 'data-facet="dimensions"' in html and 'data-facet="family"' in html
    assert 'data-facet="pack"' not in html
    option = html.split('<option value="predictive_policing_feedback_loop"')[1].split(">")[0]
    assert 'data-family="Institutions and professions"' in option


def test_pack_chips_use_readable_labels(client) -> None:
    row = client.get("/experiments").text.split('data-facet="pack"')[1].split("</fieldset>")[0]
    assert 'value="governance-starter"> Governance ' in row
    assert 'value="exploratory-library"> Exploratory ' in row
