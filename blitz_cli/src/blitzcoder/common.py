"""Shared runtime helpers for BlitzCoder CLI and LangGraph modules."""

from __future__ import annotations

import re
from typing import Any, List

from dotenv import load_dotenv
from langchain_core.embeddings import Embeddings

from blitzcoder.platform_utils import suppress_noisy_ml_logs


def safe_load_dotenv() -> bool:
    """Load .env if readable, ignoring OS permission errors on restricted files."""
    try:
        return bool(load_dotenv())
    except OSError:
        return False


class LazyHuggingFaceEmbeddings(Embeddings):
    """Defer loading sentence-transformers until semantic memory is queried/updated."""

    def __init__(
        self,
        model_name: str = "sentence-transformers/all-mpnet-base-v2",
        device: str = "cpu",
    ) -> None:
        self.model_name = model_name
        self.device = device
        self._client = None

    def _get_client(self):
        if self._client is None:
            suppress_noisy_ml_logs()
            from langchain_huggingface import HuggingFaceEmbeddings

            self._client = HuggingFaceEmbeddings(
                model_name=self.model_name,
                model_kwargs={"device": self.device},
                encode_kwargs={"normalize_embeddings": False},
            )
        return self._client

    def embed_documents(self, texts: List[str]) -> List[List[float]]:
        return self._get_client().embed_documents(texts)

    def embed_query(self, text: str) -> List[float]:
        return self._get_client().embed_query(text)


def extract_text_content(content: Any) -> str:
    """Normalize LangChain message content (str or multimodal block list) into plain text."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts: List[str] = []
        for item in content:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, dict) and "text" in item:
                parts.append(str(item["text"]))
        return "".join(parts)
    return str(content) if content is not None else ""


def extract_code_block(text: str) -> str:
    """Extract content inside the first fenced markdown block, or return stripped text."""
    match = re.search(r"```(?:\w+)?\s*\n(.*?)```", text, re.DOTALL)
    return match.group(1).strip() if match else text.strip()
