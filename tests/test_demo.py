import pytest

pytest.importorskip("streamlit")
pytest.importorskip("faiss")

from streamlit.testing.v1 import AppTest


@pytest.fixture
def app(repo_root, monkeypatch, tmp_path):
    monkeypatch.setenv("EVALGATE_DEMO_TARGET", "in-process")
    monkeypatch.setenv("EVALGATE_API_URL", "http://127.0.0.1:9")  # nothing listens here
    monkeypatch.setenv("EVALGATE_REPORT", str(tmp_path / "missing.json"))
    return AppTest.from_file(str(repo_root / "demo" / "app.py"), default_timeout=120).run()


def test_demo_answers_in_process(app):
    assert not app.exception
    app.text_area[0].input("How do I export my notes?")
    app.button[0].click().run()
    assert not app.exception
    labels = {m.label: m.value for m in app.metric}
    assert labels["Est. cost / query"].startswith("$") and int(labels["Input tokens"]) > 0
    assert any("export-and-backup.md" in e.label for e in app.expander)


def test_demo_report_tab_runs_mock_eval(app):
    assert any("No report yet" in i.value for i in app.info)
    app.multiselect[0].select("expensive-model")
    next(b for b in app.button if b.label == "Run mock eval").click().run()
    assert not app.exception
    assert any("FAILED" in e.value for e in app.error)
