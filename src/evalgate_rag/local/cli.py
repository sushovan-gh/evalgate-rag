"""``evalgate-local``: ingest, query and serve the RAG pipeline locally, without AWS.

evalgate-local ingest                       # embed eval/corpus into .local/index (FAISS)
evalgate-local query "How do I export?"     # answer from the local index
evalgate-local serve --port 8080            # POST /query on http://127.0.0.1:8080
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from .service import DEFAULT_CORPUS, LocalRag, load_settings


def _common(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--config", type=Path, help="Pipeline config (default: config/pipeline.yaml)")
    parser.add_argument("--pricing", type=Path, help="Pricing table (default: config/pricing.yaml)")
    parser.add_argument("--profile", type=Path, action="append", default=[], help="Config overrides")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="evalgate-local", description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)

    ingest = sub.add_parser("ingest", help="Sync a corpus directory into the local index")
    _common(ingest)
    ingest.add_argument(
        "--corpus", type=Path, default=Path(os.environ.get("EVALGATE_CORPUS", DEFAULT_CORPUS))
    )
    ingest.add_argument("--keep-missing", action="store_true", help="Do not delete removed documents")

    query = sub.add_parser("query", help="Answer a question from the local index")
    _common(query)
    query.add_argument("question")
    query.add_argument("--top-k", type=int)
    query.add_argument("--json", action="store_true", help="Print the raw response body")

    serve = sub.add_parser("serve", help="Run the local HTTP API")
    serve.add_argument("--host", default=os.environ.get("EVALGATE_HOST", "127.0.0.1"))
    serve.add_argument("--port", type=int, default=int(os.environ.get("EVALGATE_PORT", "8080")))
    serve.add_argument("--no-ingest", action="store_true", help="Skip syncing the corpus at startup")
    return parser


def _rag(args: argparse.Namespace) -> LocalRag:
    config, pricing = load_settings(args.config, args.pricing, args.profile)
    return LocalRag(config, pricing)


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.command == "ingest":
            from evalgate.dataset import load_corpus

            rag = _rag(args)
            report = rag.sync(load_corpus(args.corpus), prune=not args.keep_missing)
            print(json.dumps({**report.to_dict(), **rag.describe()}, indent=2))
            return 0
        if args.command == "query":
            rag = _rag(args)
            if rag.chunk_count == 0:
                print("The local index is empty; run `evalgate-local ingest` first.", file=sys.stderr)
                return 2
            answer = rag.answer(args.question, args.top_k)
            if args.json:
                print(json.dumps(answer.to_dict(include_context=True), indent=2))
            else:
                print(answer.answer, "\n")
                for c in answer.citations:
                    print(f"  [{c['rank']}] {c['source']}#{c['chunk']}  score={c['score']:.3f}")
                total = answer.cost.get("total_usd", 0.0)
                print(f"\n  tokens={vars(answer.usage)}  est. AWS cost=${total:.6f}")
            return 0
        if args.command == "serve":
            import uvicorn

            if args.no_ingest:
                os.environ["EVALGATE_AUTO_INGEST"] = "0"
            uvicorn.run("evalgate_rag.local.api:app", host=args.host, port=args.port)
            return 0
    except (OSError, ValueError, KeyError, ImportError, RuntimeError) as error:
        print(f"evalgate-local: error: {error}", file=sys.stderr)
        return 2
    return 2


if __name__ == "__main__":
    sys.exit(main())
