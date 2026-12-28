"""Mobile navigation without storage or writes."""

import numpy as np
from streamlit.testing.v1 import AppTest

from batteryflex.ui.control_example import example
from batteryflex.ui.mobile_lab import conclusion


def test_conclusion_requires_delivery_and_handles_ties() -> None:
    replay = {
        m: {"status": "MET", "objective": v}
        for m, v in zip(("RBC", "MPC", "MILP"), (-0.03, 0.02, 0.05), strict=True)
    }
    assert "**RBC**" in conclusion(replay)
    replay["RBC"]["status"] = "PARTIALLY MET"
    assert "**MPC**" in conclusion(replay)
    replay["MILP"]["objective"] = 0.020001
    assert "MPC and MILP" in conclusion(replay)
    for d in replay.values():
        d["status"] = "PARTIALLY MET"
    assert "No method" in conclusion(replay)


def test_mobile_selection_and_methods() -> None:
    app = AppTest.from_file("../mobile.py", default_timeout=30).run()
    assert not app.error and not app.exception
    css = " ".join(str(el.proto) for el in app.get("html"))
    assert "stToolbar" in css and "safe-area-inset-top" in css
    assert ".st-key-dock{position:static" in css
    assert ".st-key-dock{position:fixed" not in css
    assert "96px + env(safe-area-inset-bottom" in css
    assert [b.label for b in app.button[:4]] == ["Home", "Data", "Batteries", "Optimal Control"]
    for key in ("navData", "navBatteries", "navHome", "navControl"):
        assert not app.button(key=key).disabled
        app.button(key=key).click().run()
        assert app.session_state["page"] == key[3:]
        assert not app.exception and not app.error
    assert not app.title
    view = app.segmented_control(key="control_view")
    assert view.value == "Architecture"
    assert [e.label for e in app.expander] == [
        "Communication and timing",
        "Assumptions and sources",
    ]
    view.set_value("Control system").run()
    assert [e.label for e in app.expander if e.label.endswith("flowchart")] == [
        "RBC flowchart",
        "MPC flowchart",
        "MILP flowchart",
    ]
    assert not app.exception and len(app.latex) >= 15
    assert app.button(key="summary_matrix").label == "View matrices and solver steps"
    math = " ".join(item.value for item in app.latex)
    for size in (r"158\times1", r"45\times158", r"102\times158", r"5\times1"):
        assert size in math
    assert not any("Worked example" in e.label for e in app.expander)
    for box in app.expander:
        if box.label.startswith(("1 ·", "2 ·", "3 ·", "4 ·", "5 ·", "6 ·", "7 ·")):
            assert any("Example" in item.value for item in box.markdown), box.label
    assert not any("Assumptions" in e.label for e in app.expander)
    app.button(key="navBatteries").click().run()
    assert any("Battery model" in e.label for e in app.expander)
    assert len(app.latex) >= 5
    app.button(key="navData").click().run()
    assert not app.exception
    app.selectbox[0].select_index(0).run()
    assert len(app.table) == len(app.dataframe) == 1
    assert not app.exception and not app.error


def test_manual_match_capacity_gate() -> None:
    app = AppTest.from_file("../mobile.py", default_timeout=30).run()
    assert len(app.selectbox[0].options) == 5
    assert len(app.multiselect[0].value) == 5
    app.multiselect[0].set_value([0]).run()
    assert app.button[-1].disabled
    assert "gap" in app.warning[0].value
    app.multiselect[0].set_value([0, 1, 2, 3, 4]).run()
    assert not app.button[-1].disabled


def test_control_example_follows_both_rbc_branches_and_energy_balance() -> None:
    load, actions, states = example("RBC")
    np.testing.assert_allclose(-actions, [[1, *[2.25] * 4], [2.5, *[1.875] * 4]])
    np.testing.assert_allclose(states[1, 0], 9 - 0.5 / 0.95)
    for method in ("RBC", "MPC", "MILP"):
        demand, u, e = example(method)
        np.testing.assert_allclose(load, demand)
        np.testing.assert_allclose(-u.sum(axis=1), [10, 10])
        np.testing.assert_allclose(e[0], 9)
        np.testing.assert_allclose(e[1:], e[:-1] + 0.5 * u / 0.95)
        assert e.min() > 5


def test_compare_explains_cost_signs_and_reference_results() -> None:
    app = AppTest.from_string(
        """
from types import SimpleNamespace
from batteryflex.ui.mobile_lab import cost_comparison
replay = {m: dict(objective=v,status="MET",fulfilment_pct=100,
          weighted_terms=[v,0,0,0],import_cost_gbp=max(v,0),export_revenue_gbp=max(-v,0))
          for m,v in zip(("RBC","MPC","MILP"),(-0.1684,0,0.0016),strict=True)}
cost_comparison(replay,SimpleNamespace(weights=(1,20,1,1)))
""",
        default_timeout=30,
    ).run()
    assert not app.exception
    notes = " ".join(m.value for m in app.markdown)
    for term in ("Above zero", "**Zero**", "Below zero", "five reference replays", "-16.84p"):
        assert term in notes
