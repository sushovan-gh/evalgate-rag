import pytest

from evalgate_rag.chunking import chunk_document, document_title
from evalgate_rag.config import ChunkingConfig
from evalgate_rag.text import content_terms, estimate_tokens, split_sentences, stem

DOC = "# Title Here\n\n" + " ".join(f"w{i}" for i in range(25)) + "\n\n## Section\n\nTail words."


def test_stem_and_content_terms():
    assert stem("deploys") == "deploy"
    assert stem("policies") == "policy"
    assert stem("rotated") == stem("rotate") == stem("rotates")
    assert content_terms("The notes are syncing") == ["not", "sync"]


def test_split_sentences_handles_markdown():
    sentences = split_sentences("# Heading\n\nFirst one. Second one!\n- item")
    assert sentences == ["Heading", "First one.", "Second one!", "item"]


def test_estimate_tokens():
    assert estimate_tokens("") == 0
    assert estimate_tokens("abcd" * 10) == 10


def test_document_title_fallback():
    assert document_title(DOC, "x") == "Title Here"
    assert document_title("plain text", "fallback.md") == "fallback.md"


def test_chunk_windows_overlap_and_header():
    chunks = chunk_document("docs/a.md", DOC, ChunkingConfig(chunk_size=10, chunk_overlap=3))
    assert all(c.text.startswith("Title Here\n") for c in chunks)
    first, second = chunks[0].text.split("\n")[1].split(), chunks[1].text.split("\n")[1].split()
    assert first[-3:] == second[:3]
    assert "Section" in chunks[-1].text and "Tail" in chunks[-1].text
    assert [c.index for c in chunks] == list(range(len(chunks)))


def test_chunk_keys_are_stable_and_scoped_per_source():
    cfg = ChunkingConfig(chunk_size=10, chunk_overlap=0)
    a1 = chunk_document("a.md", DOC, cfg)
    a2 = chunk_document("a.md", DOC, cfg)
    b = chunk_document("b.md", DOC, cfg)
    assert [c.key for c in a1] == [c.key for c in a2]
    assert a1[0].key.split("#")[0] != b[0].key.split("#")[0]


def test_chunk_without_title_and_empty_doc():
    chunks = chunk_document("a.md", DOC, ChunkingConfig(chunk_size=50, chunk_overlap=0, include_title=False))
    assert len(chunks) == 1 and not chunks[0].text.startswith("Title Here")
    assert chunk_document("a.md", "# Only a title\n", ChunkingConfig()) == []


@pytest.mark.parametrize("size,overlap", [(0, 0), (10, 10), (10, -1)])
def test_invalid_chunking_config(size, overlap):
    with pytest.raises(ValueError):
        ChunkingConfig(chunk_size=size, chunk_overlap=overlap)
