"""Streamlit demo: ask the RAG pipeline questions and inspect the latest eval gate report.

    make demo                      # or: streamlit run demo/app.py

Targets
    Local API     the FastAPI app from `evalgate-local serve` / `docker compose up` (default)
    In-process    builds the pipeline inside this app from config/pipeline.yaml (no server needed)
    AWS API       a deployed API Gateway endpoint, SigV4-signed with your local AWS credentials

Environment: EVALGATE_API_URL (local API, default http://localhost:8080), EVALGATE_AWS_API_URL,
EVALGATE_DEMO_TARGET (local-api | in-process | aws), EVALGATE_REPORT (default reports/report.json).
"""

from __future__ import annotations

import contextlib
import io
import json
import os
import tempfile
import urllib.request
from dataclasses import replace
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import pandas as pd
import streamlit as st
import yaml

from evalgate.dataset import load_corpus, load_golden
from evalgate.runner import HttpApiTarget
from evalgate_rag.local.service import LocalRag, load_settings

ROOT = Path(os.environ.get("EVALGATE_ROOT", Path(__file__).resolve().parents[1]))
CONFIG = ROOT / "config" / "pipeline.yaml"
PRICING = ROOT / "config" / "pricing.yaml"
CORPUS = ROOT / "eval" / "corpus"
GOLDEN = ROOT / "eval" / "golden.jsonl"
PROFILES_DIR = ROOT / "eval" / "profiles"
REPORT = Path(os.environ.get("EVALGATE_REPORT", ROOT / "reports" / "report.json"))
LOCAL_API_URL = os.environ.get("EVALGATE_API_URL", "http://localhost:8080")

TARGETS = {"local-api": "Local API", "in-process": "In-process", "aws": "AWS API"}
METRIC_LABELS = {
    "recall_at_k": "Recall@k",
    "mrr": "MRR",
    "faithfulness": "Faithfulness",
    "answer_relevance": "Answer relevance",
    "cost_per_query_usd": "Cost / query (USD)",
}

st.set_page_config(page_title="evalgate-rag demo", page_icon="🔎", layout="wide")


# -- helpers --------------------------------------------------------------------------------------
def local_api_health(url: str) -> dict[str, Any] | None:
    if urlparse(url).scheme not in {"http", "https"}:
        return None
    try:
        with urllib.request.urlopen(url.rstrip("/") + "/healthz", timeout=2) as response:  # noqa: S310
            return json.loads(response.read())
    except (OSError, ValueError):
        return None


@st.cache_data
def pricing_table() -> dict[str, Any]:
    return yaml.safe_load(PRICING.read_text()) or {}


@st.cache_data
def golden_questions() -> list[str]:
    return [e.question for e in load_golden(GOLDEN)]


def profiles() -> dict[str, Path | None]:
    found = {p.stem: p for p in sorted(PROFILES_DIR.glob("*.yaml"))}
    return {"default": None, **found}


@st.cache_resource(show_spinner="Building the in-process index…")
def in_process_rag(profile: str, model_id: str) -> LocalRag:
    path = profiles()[profile]
    config, pricing = load_settings(CONFIG, PRICING, [path] if path else [])
    config = replace(config, generation=replace(config.generation, model_id=model_id))
    rag = LocalRag(config, pricing, persist=False)
    rag.sync(load_corpus(CORPUS))
    return rag


def ask(target: str, question: str, top_k: int, settings: dict[str, Any]) -> dict[str, Any]:
    if target == "in-process":
        rag = in_process_rag(settings["profile"], settings["model"])
        answer = rag.answer(question, top_k)
        return {**answer.to_dict(include_context=True), "config_fingerprint": rag.config.fingerprint()}
    url = settings["local_url"] if target == "local-api" else settings["aws_url"]
    client = HttpApiTarget(url, settings["region"], sign=target == "aws" and settings["sign"])
    client.answer(question, top_k)
    return client.last_response


def run_mock_eval(profile_paths: list[Path]) -> tuple[int, dict[str, Any], str]:
    from evalgate.cli import main as evalgate_main

    out = Path(tempfile.mkdtemp(prefix="evalgate-demo-"))
    argv = [
        "run", "--mode", "mock", "--no-gate", "--out", str(out),
        "--config", str(CONFIG), "--pricing", str(PRICING), "--dataset", str(GOLDEN),
        "--corpus", str(CORPUS), "--thresholds", str(ROOT / "eval" / "thresholds.yaml"),
        "--baseline", str(ROOT / "eval" / "baseline.json"),
    ]  # fmt: skip
    for path in profile_paths:
        argv += ["--profile", str(path)]
    buffer = io.StringIO()
    with contextlib.redirect_stdout(buffer), contextlib.redirect_stderr(buffer):
        code = evalgate_main(argv)
    report = json.loads((out / "report.json").read_text()) if (out / "report.json").exists() else {}
    return code, report, buffer.getvalue()


def fmt_metric(metric: str, value: float | None) -> str:
    if value is None:
        return "-"
    return f"${value:.6f}" if metric.endswith("_usd") else f"{value:.3f}"


# -- sidebar --------------------------------------------------------------------------------------
health = local_api_health(LOCAL_API_URL)
default_target = os.environ.get("EVALGATE_DEMO_TARGET") or ("local-api" if health else "in-process")
models = [m for m, rates in (pricing_table().get("models") or {}).items() if "output_per_1k" in rates]
base_config, _ = load_settings(CONFIG, PRICING)
default_model = base_config.generation.model_id

with st.sidebar:
    st.header("Settings")
    target = st.radio(
        "Target",
        list(TARGETS),
        index=list(TARGETS).index(default_target) if default_target in TARGETS else 0,
        format_func=TARGETS.__getitem__,
    )
    top_k = st.slider("top-k", 1, 20, base_config.retrieval.top_k)
    in_process = target == "in-process"
    model = st.selectbox(
        "Generation model (priced as)",
        models,
        index=models.index(default_model) if default_model in models else 0,
        disabled=not in_process,
        help="Selects the Bedrock model used for the cost estimate (and for generation on AWS). "
        "API targets use the model they were deployed with.",
    )
    profile = st.selectbox(
        "Config profile",
        list(profiles()),
        disabled=not in_process,
        help="Overrides from eval/profiles merged into config/pipeline.yaml.",
    )
    local_url = LOCAL_API_URL
    aws_url = os.environ.get("EVALGATE_AWS_API_URL", "")
    region = os.environ.get("AWS_REGION", "us-east-1")
    sign = True
    if target == "local-api":
        local_url = st.text_input("Local API URL", LOCAL_API_URL)
        status = local_api_health(local_url)
        if status:
            st.success(f"API up · {status['chunks']} chunks · {status['embedding_provider']} embeddings")
        else:
            st.warning("Local API not reachable. Start it with `make local` or switch to In-process.")
    elif target == "aws":
        aws_url = st.text_input(
            "API URL", aws_url, placeholder="https://abc123.execute-api.us-east-1.amazonaws.com"
        )
        region = st.text_input("AWS region", region)
        sign = st.checkbox("Sign requests (SigV4, IAM auth)", value=True)
    st.caption(
        "Costs are estimates for serving the query on AWS, from config/pricing.yaml, "
        "even when the answer was produced locally."
    )

settings = {
    "profile": profile,
    "model": model,
    "local_url": local_url,
    "aws_url": aws_url,
    "region": region,
    "sign": sign,
}

st.title("evalgate-rag")
st.caption("Eval-gated RAG: every answer shows its sources, retrieval scores, tokens and cost.")
ask_tab, report_tab = st.tabs(["Ask", "Eval gate report"])

# -- ask tab --------------------------------------------------------------------------------------
with ask_tab:
    example = st.selectbox("Example questions", ["", *golden_questions()], index=0)
    with st.form("ask"):
        question = st.text_area("Question", value=example, height=80, max_chars=2000)
        submitted = st.form_submit_button("Ask", type="primary")
    if submitted and question.strip():
        try:
            with st.spinner("Retrieving and generating…"):
                result = ask(target, question.strip(), top_k, settings)
        except Exception as error:  # noqa: BLE001 - surface any target error in the UI
            st.error(f"Request failed: {error}")
            result = None
        if result:
            st.subheader("Answer")
            st.write(result.get("answer", ""))
            usage = result.get("usage", {})
            cost = result.get("cost_usd", {})
            cols = st.columns(5)
            cols[0].metric("Est. cost / query", f"${cost.get('total_usd', 0.0):.6f}")
            cols[1].metric("Input tokens", usage.get("input_tokens", 0))
            cols[2].metric("Output tokens", usage.get("output_tokens", 0))
            cols[3].metric("Embedding tokens", usage.get("embedding_tokens", 0))
            cols[4].metric("Latency", f"{result.get('latency_ms', 0.0):.0f} ms")
            fingerprint = result.get("config_fingerprint", "-")
            st.caption(f"config fingerprint `{fingerprint}` · target {TARGETS[target]}")

            citations = result.get("citations", [])
            contexts = result.get("contexts", [])
            st.subheader("Cited sources")
            if citations:
                st.dataframe(
                    pd.DataFrame(citations).set_index("rank"),
                    width="stretch",
                    column_config={
                        "score": st.column_config.ProgressColumn("score", min_value=0.0, max_value=1.0)
                    },
                )
                for citation, text in zip(citations, contexts, strict=False):
                    label = f"[{citation['rank']}] {citation['source']} · chunk {citation['chunk']}"
                    with st.expander(f"{label} · score {citation['score']:.3f}"):
                        st.text(text)
            else:
                st.info("No chunks retrieved above retrieval.min_score.")
            if cost:
                with st.expander("Cost breakdown (USD)"):
                    st.dataframe(pd.DataFrame([cost]).T.rename(columns={0: "usd"}), width="stretch")

# -- report tab -----------------------------------------------------------------------------------
with report_tab:
    left, right = st.columns([3, 2])
    with right:
        eval_profiles = st.multiselect("Profiles for a mock run", [p for p in profiles() if p != "default"])
        if st.button("Run mock eval", type="primary"):
            with st.spinner("Running the golden dataset…"):
                code, run_report, log = run_mock_eval([profiles()[p] for p in eval_profiles])
            st.session_state["report"] = run_report
            st.session_state["report_source"] = f"mock run ({', '.join(eval_profiles) or 'default config'})"
            if code == 2:
                st.error(log[-2000:])
    report: dict[str, Any] | None = st.session_state.get("report")
    source = st.session_state.get("report_source", "")
    if report is None and REPORT.exists():
        report = json.loads(REPORT.read_text())
        source = str(REPORT.relative_to(ROOT) if REPORT.is_relative_to(ROOT) else REPORT)
    with left:
        if not report:
            st.info("No report yet. Run `make eval` (writes reports/report.json) or press **Run mock eval**.")
        else:
            verdict = "PASSED" if report["passed"] else "FAILED"
            (st.success if report["passed"] else st.error)(
                f"Eval gate {verdict} · mode `{report['mode']}` · config `{report['config_fingerprint']}`"
            )
            st.caption(f"Source: {source}")
    if report:
        baseline = report.get("baseline") or {}
        metrics = report["metrics"]
        rows = []
        for check in report["checks"]:
            metric = check["metric"]
            rows.append(
                {
                    "metric": METRIC_LABELS.get(metric, metric),
                    "value": fmt_metric(metric, check["value"]),
                    "gate": f"{check['kind']} {check['comparator']} {fmt_metric(metric, check['limit'])}",
                    "baseline": fmt_metric(metric, baseline.get(metric)),
                    "status": "✅ pass" if check["passed"] else "❌ fail",
                }
            )
        st.subheader("Metrics vs thresholds vs baseline")
        st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True)
        cols = st.columns(4)
        cols[0].metric("Cost / 1k queries", f"${metrics.get('cost_per_1k_queries_usd', 0.0):.4f}")
        cols[1].metric("Avg input tokens", metrics.get("avg_input_tokens", 0))
        cols[2].metric("Avg output tokens", metrics.get("avg_output_tokens", 0))
        cols[3].metric("p95 latency", f"{metrics.get('p95_latency_ms', 0.0):.1f} ms")
        examples = report.get("examples") or []
        if examples:
            with st.expander(f"Per-question results ({len(examples)})"):
                table = pd.DataFrame(
                    [
                        {"id": e["id"], "question": e["question"], **e["scores"], "cost_usd": e["cost_usd"]}
                        for e in examples
                    ]
                ).sort_values(["recall_at_k", "answer_relevance"])
                st.dataframe(table, width="stretch", hide_index=True)
