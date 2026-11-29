"""
retrieval.py - Markdown Heading Chunker and Lexical (TF-IDF) RAG (T3.10).

Follows Master Plan Section 21.4:
  - RAG is used ONLY for definitions, methodology, and metric explanations (Intent I13).
  - Numbers come from SQL; definitions come from documentation.
  - Chunks markdown documentation by heading (preserving doc name and section title).
  - Uses scikit-learn TF-IDF vectorization with cosine similarity.
  - Threshold guard: If best chunk score < threshold, returns empty (safe refusal).
"""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any, Dict, List, Optional
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity


class DocumentChunk:
    def __init__(self, doc_name: str, heading: str, content: str):
        self.doc_name = doc_name
        self.heading = heading
        self.content = content.strip()

    def to_dict(self) -> Dict[str, str]:
        return {
            "doc_name": self.doc_name,
            "heading": self.heading,
            "content": self.content
        }


def chunk_markdown_file(file_path: Path) -> List[DocumentChunk]:
    """Splits a Markdown file into section chunks based on markdown headings."""
    if not file_path.exists():
        return []

    try:
        text = file_path.read_text(encoding="utf-8")
    except Exception:
        return []

    lines = text.splitlines()
    chunks: List[DocumentChunk] = []

    current_heading = "Overview"
    current_lines: List[str] = []
    doc_name = file_path.name

    for line in lines:
        header_match = re.match(r"^(#{1,3})\s+(.*)$", line)
        if header_match:
            # Save previous chunk if non-empty
            if current_lines:
                chunk_body = "\n".join(current_lines).strip()
                if len(chunk_body) > 40:  # Skip trivial headings
                    chunks.append(DocumentChunk(doc_name, current_heading, chunk_body))
            current_heading = header_match.group(2).strip()
            current_lines = []
        else:
            current_lines.append(line)

    if current_lines:
        chunk_body = "\n".join(current_lines).strip()
        if len(chunk_body) > 40:
            chunks.append(DocumentChunk(doc_name, current_heading, chunk_body))

    return chunks


class DocumentationIndex:
    """In-memory TF-IDF index for documentation chunks."""

    def __init__(self, root_dir: Optional[Path] = None):
        self.root_dir = root_dir or Path(__file__).resolve().parent.parent
        self.chunks: List[DocumentChunk] = []
        self.vectorizer: Optional[TfidfVectorizer] = None
        self.tfidf_matrix: Optional[np.ndarray] = None
        self._build_index()

    def _get_corpus_files(self) -> List[Path]:
        """Locates all relevant markdown documents in the repository."""
        target_patterns = [
            self.root_dir / "copilot" / "semantic_layer.md",
            self.root_dir / "Dont_upload" / "docs" / "business_questions_and_kpis.md",
            self.root_dir / "Dont_upload" / "docs" / "ml_methodology.md",
            self.root_dir / "Dont_upload" / "docs" / "model_card.md",
            self.root_dir / "reports" / "stats" / "loan_statistics.md",
            self.root_dir / "dashboard" / "powerbi_spec.md",
            self.root_dir / "README.md",
        ]
        return [p for p in target_patterns if p.exists()]

    def _build_index(self) -> None:
        """Parses all corpus files and computes TF-IDF vectors."""
        files = self._get_corpus_files()
        all_chunks: List[DocumentChunk] = []
        for f in files:
            all_chunks.extend(chunk_markdown_file(f))

        self.chunks = all_chunks
        if not self.chunks:
            return

        corpus = [f"{c.heading}\n{c.content}" for c in self.chunks]
        self.vectorizer = TfidfVectorizer(
            stop_words="english",
            ngram_range=(1, 2),
            max_df=0.85,
            min_df=1
        )
        self.tfidf_matrix = self.vectorizer.fit_transform(corpus)

    def search(self, query: str, top_k: int = 3, threshold: float = 0.04) -> List[Dict[str, Any]]:
        """
        Retrieves the most relevant passages for a query.
        Returns empty list if similarity is below threshold.
        """
        if not self.chunks or self.vectorizer is None or self.tfidf_matrix is None:
            return []

        q_vec = self.vectorizer.transform([query])
        sims = cosine_similarity(q_vec, self.tfidf_matrix)[0].copy()

        # Keyword boost: if any alphanumeric token >= 4 chars in query appears directly in chunk content/heading, boost score
        tokens = [t.lower() for t in re.findall(r"[a-zA-Z0-9_]{4,}", query) if t.lower() not in {"what", "does", "mean", "from", "with", "this"}]
        for i, chunk in enumerate(self.chunks):
            content_lower = chunk.content.lower()
            heading_lower = chunk.heading.lower()
            for tok in tokens:
                if tok in content_lower or tok in heading_lower:
                    sims[i] += 0.15

        top_indices = np.argsort(sims)[::-1][:top_k]
        results = []

        for idx in top_indices:
            score = float(sims[idx])
            if score >= threshold:
                chunk = self.chunks[idx]
                results.append({
                    "doc_name": chunk.doc_name,
                    "heading": chunk.heading,
                    "content": chunk.content,
                    "score": round(score, 4)
                })

        return results


# Global singleton index
_GLOBAL_INDEX: Optional[DocumentationIndex] = None


def get_doc_index() -> DocumentationIndex:
    global _GLOBAL_INDEX
    if _GLOBAL_INDEX is None:
        _GLOBAL_INDEX = DocumentationIndex()
    return _GLOBAL_INDEX


def retrieve_definitions(query: str, top_k: int = 2) -> List[Dict[str, Any]]:
    """Helper function to search documentation passages."""
    idx = get_doc_index()
    return idx.search(query, top_k=top_k)
