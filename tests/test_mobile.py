"""Mobile navigation without storage or writes."""

from streamlit.testing.v1 import AppTest


def test_mobile_selection_and_methods() -> None:
    app = AppTest.from_file("../mobile.py", default_timeout=30).run()
    assert not app.error and not app.exception
    app.button(key="navLab").click().run()
    app.button[4].click().run()
    assert app.title[0].value == "How the methods work"
    assert len(app.latex) >= 6
    app.button(key="navData").click().run()
    assert not app.dataframe
    app.selectbox[0].select_index(0).run()
    assert len(app.table) == len(app.dataframe) == 1
    assert not app.exception and not app.error
