"""Compatibility exports; canonical implementation belongs to its business module."""

from fourgoats_assistant.bootstrap.credentials import project_groq_key as project_groq_key
from fourgoats_assistant.bootstrap.retrieval import compose_retriever as compose_retriever
from fourgoats_assistant.entrypoints.answer_cli import ROOT as ROOT
from fourgoats_assistant.entrypoints.answer_cli import main as main

if __name__ == "__main__":
    raise SystemExit(main())
