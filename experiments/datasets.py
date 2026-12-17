"""Evaluation datasets: the bundled golden set plus public benchmarks downloaded on demand.

Public data is never committed. It is downloaded into .local/experiments/data (gitignored),
verified against a pinned SHA-256, and converted into the harness format (golden examples plus a
{source: markdown} corpus).

* golden   - eval/golden.jsonl over eval/corpus (28 questions, 8 documents), Apache-2.0, this repo.
* squad    - SQuAD v1.1 dev (Rajpurkar et al., 2016), CC BY-SA 4.0. A seeded subset of articles is
             used; every paragraph is a document, so retrieval must find the right paragraph among
             many paragraphs on the same topic.
* scifact  - BEIR SciFact test split (Wadden et al., 2020; Thakur et al., 2021), CC BY-NC 2.0.
             Retrieval only: there are no reference answers, so answer metrics are not reported.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import random
import urllib.request
import zipfile
from dataclasses import dataclass
from pathlib import Path

from evalgate.dataset import GoldenExample, load_corpus, load_golden

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / ".local" / "experiments" / "data"

SOURCES = {
    "squad": {
        "url": "https://rajpurkar.github.io/SQuAD-explorer/dataset/dev-v1.1.json",
        "file": "squad-dev-v1.1.json",
        "sha256": "95aa6a52d5d6a735563366753ca50492a658031da74f301ac5238b03966972c9",
        "license": "CC BY-SA 4.0",
        "citation": "Rajpurkar, Zhang, Lopyrev, Liang. SQuAD: 100,000+ Questions for Machine "
        "Comprehension of Text. EMNLP 2016.",
    },
    "scifact": {
        "url": "https://public.ukp.informatik.tu-darmstadt.de/thakur/BEIR/datasets/scifact.zip",
        "file": "scifact.zip",
        "sha256": "536e14446a0ba56ed1398ab1055f39fe852686ecad24a6306c80c490fa8e0165",
        "license": "CC BY-NC 2.0",
        "citation": "Wadden et al. Fact or Fiction: Verifying Scientific Claims. EMNLP 2020; "
        "Thakur et al. BEIR: A Heterogeneous Benchmark for Zero-shot Evaluation of Information "
        "Retrieval Models. NeurIPS 2021 Datasets and Benchmarks.",
    },
}

SQUAD_ARTICLES = 10  # articles sampled from the 48 in SQuAD v1.1 dev
SQUAD_SEED = 13


@dataclass
class Dataset:
    name: str
    examples: list[GoldenExample]
    corpus: dict[str, str]
    has_answers: bool = True

    def subset(self, n: int, seed: int = 0) -> Dataset:
        """Seeded random subset of the questions (corpus unchanged)."""
        if n >= len(self.examples):
            return self
        picked = random.Random(seed).sample(self.examples, n)  # noqa: S311 - sampling, not crypto
        order = {e.id: i for i, e in enumerate(self.examples)}
        picked.sort(key=lambda e: order[e.id])
        return Dataset(f"{self.name}-{n}", picked, self.corpus, self.has_answers)


def _download(name: str) -> Path:
    spec = SOURCES[name]
    path = DATA_DIR / spec["file"]
    if not path.exists():
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        with urllib.request.urlopen(spec["url"], timeout=300) as response:  # noqa: S310 - fixed https URL
            path.write_bytes(response.read())
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if digest != spec["sha256"]:
        raise RuntimeError(f"{path} has SHA-256 {digest}, expected {spec['sha256']}")
    return path


def load_golden_set() -> Dataset:
    return Dataset("golden", load_golden(ROOT / "eval/golden.jsonl"), load_corpus(ROOT / "eval/corpus"))


def load_squad(n_questions: int = 300, seed: int = SQUAD_SEED) -> Dataset:
    data = json.loads(_download("squad").read_text())["data"]
    rng = random.Random(seed)  # noqa: S311 - sampling, not crypto
    article_ids = sorted(rng.sample(range(len(data)), SQUAD_ARTICLES))
    corpus: dict[str, str] = {}
    examples: list[GoldenExample] = []
    for a in article_ids:
        article = data[a]
        title = article["title"].replace("_", " ")
        for p, paragraph in enumerate(article["paragraphs"]):
            source = f"squad-a{a:02d}-p{p:03d}.md"
            corpus[source] = f"# {title}\n\n{paragraph['context'].strip()}\n"
            for qa in paragraph["qas"]:
                examples.append(
                    GoldenExample(
                        id=qa["id"],
                        question=qa["question"].strip(),
                        relevant_sources=[source],
                        reference_answer=qa["answers"][0]["text"].strip(),
                        tags=[title],
                    )
                )
    full = Dataset("squad", examples, corpus)
    return full.subset(n_questions, seed) if n_questions else full


def load_scifact(n_questions: int = 300) -> Dataset:
    with zipfile.ZipFile(_download("scifact")) as archive:
        corpus: dict[str, str] = {}
        with archive.open("scifact/corpus.jsonl") as handle:
            for line in io.TextIOWrapper(handle, encoding="utf-8"):
                row = json.loads(line)
                corpus[f"scifact-{row['_id']}.md"] = f"# {row['title'].strip()}\n\n{row['text'].strip()}\n"
        queries: dict[str, str] = {}
        with archive.open("scifact/queries.jsonl") as handle:
            for line in io.TextIOWrapper(handle, encoding="utf-8"):
                row = json.loads(line)
                queries[row["_id"]] = row["text"]
        relevant: dict[str, list[str]] = {}
        with archive.open("scifact/qrels/test.tsv") as handle:
            reader = csv.DictReader(io.TextIOWrapper(handle, encoding="utf-8"), delimiter="\t")
            for row in reader:
                if int(row["score"]) > 0:
                    relevant.setdefault(row["query-id"], []).append(f"scifact-{row['corpus-id']}.md")
    examples = [
        GoldenExample(id=f"scifact-{qid}", question=queries[qid], relevant_sources=docs, reference_answer="")
        for qid, docs in sorted(relevant.items(), key=lambda item: int(item[0]))
    ]
    full = Dataset("scifact", examples, corpus, has_answers=False)
    return full.subset(n_questions, 0) if n_questions else full


def load(name: str) -> Dataset:
    """Load by name: golden, squad (300 q), squad100, scifact (300 q)."""
    if name == "golden":
        return load_golden_set()
    if name == "squad":
        return load_squad(300)
    if name == "squad100":
        return load_squad(300).subset(100, seed=1)
    if name == "scifact":
        return load_scifact(300)
    raise ValueError(f"unknown dataset {name!r}")


if __name__ == "__main__":
    for dataset_name in ("golden", "squad", "squad100", "scifact"):
        ds = load(dataset_name)
        print(f"{dataset_name}: {len(ds.examples)} questions, {len(ds.corpus)} documents")
