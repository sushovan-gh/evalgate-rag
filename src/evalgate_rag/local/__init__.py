"""Local mode: run the same RAG pipeline on a laptop, in Docker or in Codespaces without AWS.

* ``providers``: offline/self-hosted embedders and generators (sentence-transformers, any
  OpenAI-compatible chat endpoint such as Ollama, vLLM or llama.cpp server).
* ``service``: builds the pipeline from ``config/pipeline.yaml`` and keeps a persistent FAISS index
  in sync with a corpus directory.
* ``api``: FastAPI app exposing the same ``POST /query`` contract as the deployed Lambda.
* ``cli``: the ``evalgate-local`` command (``ingest``, ``query``, ``serve``).
"""
