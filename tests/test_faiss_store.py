import json

import pytest

faiss = pytest.importorskip("faiss")

from evalgate_rag.embeddings import HashingEmbedder  # noqa: E402
from evalgate_rag.vectorstores import InMemoryVectorStore, Record, from_env  # noqa: E402
from evalgate_rag.vectorstores.faiss_store import FaissVectorStore  # noqa: E402

TEXTS = {
    "a#0": "encryption keys are rotated every ninety days",
    "b#0": "export notebooks as markdown zip archives",
    "c#0": "offline sync resolves conflicts on reconnect",
    "d#0": "billing plans include free pro and team tiers",
}


def records(dims=64):
    embedder = HashingEmbedder(dims)
    return [Record(k, embedder.embed_one(t), {"source": k[0], "text": t}) for k, t in TEXTS.items()]


def test_query_matches_in_memory_cosine_store():
    faiss_store, memory = FaissVectorStore(64), InMemoryVectorStore()
    faiss_store.upsert(records())
    memory.upsert(records())
    query = HashingEmbedder(64).embed_one("how often are encryption keys rotated")
    got = faiss_store.query(query, 3)
    want = memory.query(query, 3)
    assert [h.key for h in got] == [h.key for h in want]
    for g, w in zip(got, want):
        assert g.score == pytest.approx(w.score, abs=1e-5)
        assert g.metadata == w.metadata
    assert got[0].key == "a#0"


def test_cosine_normalises_unnormalised_vectors():
    store = FaissVectorStore(2)
    store.upsert([Record("x", [10.0, 0.0], {}), Record("y", [0.0, 0.5], {})])
    hits = store.query([3.0, 0.0], 2)
    assert hits[0].key == "x" and hits[0].score == pytest.approx(1.0)
    assert hits[1].score == pytest.approx(0.0, abs=1e-6)


def test_upsert_replaces_and_delete_removes():
    store = FaissVectorStore(2)
    store.upsert([Record("x", [1.0, 0.0], {"v": 1}), Record("y", [0.0, 1.0], {"v": 1})])
    store.upsert([Record("x", [0.0, 1.0], {"v": 2})])
    assert len(store) == 2
    hits = store.query([0.0, 1.0], 5)
    assert {h.key for h in hits} == {"x", "y"}
    assert next(h for h in hits if h.key == "x").metadata == {"v": 2}
    store.delete(["x", "missing"])
    assert len(store) == 1 and store.keys() == ["y"]
    assert [h.key for h in store.query([1.0, 0.0], 5)] == ["y"]


def test_last_write_wins_within_batch_and_empty_cases():
    store = FaissVectorStore(2)
    assert store.query([1.0, 0.0], 3) == []
    store.upsert([])
    store.upsert([Record("x", [1.0, 0.0], {"v": 1}), Record("x", [0.0, 1.0], {"v": 2})])
    assert len(store) == 1 and store.query([0.0, 1.0], 1)[0].metadata == {"v": 2}
    assert store.query([1.0, 0.0], 0) == []


def test_euclidean_metric_scores():
    store = FaissVectorStore(2, metric="euclidean")
    store.upsert([Record("near", [1.0, 1.0], {}), Record("far", [5.0, 5.0], {})])
    hits = store.query([1.0, 1.0], 2)
    assert [h.key for h in hits] == ["near", "far"]
    assert hits[0].score == pytest.approx(1.0)
    assert 0 < hits[1].score < 1


def test_validation_errors():
    with pytest.raises(ValueError):
        FaissVectorStore(0)
    with pytest.raises(ValueError):
        FaissVectorStore(2, metric="dot")
    store = FaissVectorStore(2)
    with pytest.raises(ValueError):
        store.upsert([Record("x", [1.0, 0.0, 0.0], {})])


def test_persistence_round_trip(tmp_path):
    store = FaissVectorStore(64, index_dir=tmp_path)
    store.upsert(records())
    store.delete(["d#0"])
    store.extra = {"note": "kept"}
    store.save()
    assert (tmp_path / "index.faiss").exists()
    state = json.loads((tmp_path / "store.json").read_text())
    assert state["dimension"] == 64 and "d#0" not in state["keys"]
    assert not list(tmp_path.glob("*.tmp"))

    reopened = FaissVectorStore.open(tmp_path, 64)
    assert len(reopened) == 3 and reopened.extra == {"note": "kept"}
    query = HashingEmbedder(64).embed_one("export markdown")
    assert reopened.query(query, 1)[0].key == store.query(query, 1)[0].key == "b#0"
    # New ids continue after the persisted ones, so later upserts never collide.
    reopened.upsert([Record("e#0", query, {})])
    assert len(reopened) == 4 and reopened.query(query, 1)[0].key == "e#0"


def test_open_empty_directory_and_mismatch(tmp_path):
    empty = FaissVectorStore.open(tmp_path / "missing", 8)
    assert len(empty) == 0
    store = FaissVectorStore(8, index_dir=tmp_path)
    store.upsert([Record("x", [1.0] * 8, {})])
    store.save()
    with pytest.raises(ValueError, match="dimension"):
        FaissVectorStore.open(tmp_path, 16)


def test_from_env_faiss(tmp_path):
    store = from_env(
        {"VECTOR_STORE_BACKEND": "faiss", "EVALGATE_INDEX_DIR": str(tmp_path), "EMBEDDING_DIMENSIONS": "4"}
    )
    assert isinstance(store, FaissVectorStore) and store.dimension == 4
