"""Retrieval over approved nutrition/disease-education content (PRD §6 'RAG').

Default retriever: in-process BM25 (no external services) so the MVP runs anywhere.
Production option: QdrantRetriever with BGE-M3 embeddings, enabled via NUTRICARE_RAG_BACKEND=qdrant
(requires `pip install qdrant-client FlagEmbedding`). Both return the same Passage objects, and both
only ever index documents whose front matter says `status: approved`.
"""
from __future__ import annotations

import math
import os
import re
from collections import Counter
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from ..config import get_settings
from .llm import LLMClient, guard_text, load_prompt

_TOKEN = re.compile(r"[a-z0-9]+")
_STOP = set("a an and are as at be by can do does for from how i in is it its me my of on or should the this to what when which with you your".split())
MIN_SCORE = 1.5
MIN_QUERY_COVERAGE = 0.5  # share of the query's IDF mass the passage must contain


@dataclass(frozen=True)
class Passage:
    doc_id: str
    title: str
    section: str
    text: str
    source: str
    source_url: str | None
    reviewer: str
    version: str
    audience: tuple[str, ...]


def _stem(t: str) -> str:
    """Very light suffix stripping so 'fasting'/'fast', 'salts'/'salt' match."""
    for suf in ("ing", "ed", "es", "s"):
        if len(t) > len(suf) + 3 and t.endswith(suf):
            return t[: -len(suf)]
    return t


def _tokens(text: str) -> list[str]:
    return [_stem(t) for t in _TOKEN.findall(text.lower()) if t not in _STOP]


def parse_doc(path: Path) -> list[Passage]:
    raw = path.read_text(encoding="utf-8")
    m = re.match(r"^---\n(.*?)\n---\n(.*)$", raw, re.S)
    if not m:
        return []
    meta = dict(line.split(":", 1) for line in m.group(1).splitlines() if ":" in line)
    meta = {k.strip(): v.strip() for k, v in meta.items()}
    if meta.get("status") != "approved":
        return []
    out = []
    for block in re.split(r"^## ", m.group(2), flags=re.M):
        block = block.strip()
        if not block:
            continue
        section, _, body = block.partition("\n")
        out.append(Passage(
            doc_id=meta["id"], title=meta.get("title", meta["id"]), section=section.strip(),
            text=" ".join(body.split()), source=meta.get("source", ""), source_url=meta.get("source_url"),
            reviewer=meta.get("reviewer", ""), version=meta.get("version", "1"),
            audience=tuple(a.strip() for a in meta.get("audience", "general").split(",")),
        ))
    return out


class BM25Retriever:
    def __init__(self, passages: list[Passage], k1: float = 1.5, b: float = 0.75) -> None:
        self.passages = passages
        self.docs = [_tokens(f"{p.title} {p.section} {p.text}") for p in passages]
        self.k1, self.b = k1, b
        self.avgdl = sum(map(len, self.docs)) / max(len(self.docs), 1)
        df: Counter = Counter()
        for d in self.docs:
            df.update(set(d))
        n = len(self.docs)
        self.idf = {t: math.log(1 + (n - c + 0.5) / (c + 0.5)) for t, c in df.items()}
        self.tf = [Counter(d) for d in self.docs]

    def search(self, query: str, k: int = 3) -> list[tuple[Passage, float]]:
        q = list(dict.fromkeys(_tokens(query)))
        unseen_idf = max(self.idf.values(), default=1.0) + 1.0  # words absent from the corpus weigh the most
        q_mass = sum(self.idf.get(t, unseen_idf) for t in q) or 1.0
        scores = []
        for i, tf in enumerate(self.tf):
            dl = len(self.docs[i])
            s = 0.0
            covered = 0.0
            for t in q:
                if t in tf:
                    covered += self.idf[t]
                    s += self.idf[t] * tf[t] * (self.k1 + 1) / (tf[t] + self.k1 * (1 - self.b + self.b * dl / self.avgdl))
            # Off-topic questions that share one common word with a passage are not "grounded".
            if s > 0 and covered / q_mass >= MIN_QUERY_COVERAGE:
                scores.append((self.passages[i], s))
        scores.sort(key=lambda x: -x[1])
        return scores[:k]


class QdrantRetriever:  # pragma: no cover - optional production backend
    """BGE-M3 dense retrieval in Qdrant. Index built at startup from the same approved docs."""

    def __init__(self, passages: list[Passage]) -> None:
        from FlagEmbedding import BGEM3FlagModel  # type: ignore
        from qdrant_client import QdrantClient, models as qm  # type: ignore

        self.passages = passages
        self.model = BGEM3FlagModel("BAAI/bge-m3", use_fp16=True)
        self.client = QdrantClient(url=os.environ.get("NUTRICARE_QDRANT_URL", "http://localhost:6333"))
        self.collection = "nutricare_education"
        vecs = self.model.encode([f"{p.title}. {p.section}. {p.text}" for p in passages])["dense_vecs"]
        self.client.recreate_collection(self.collection, vectors_config=qm.VectorParams(size=len(vecs[0]), distance=qm.Distance.COSINE))
        self.client.upsert(self.collection, points=[qm.PointStruct(id=i, vector=v.tolist(), payload={"i": i}) for i, v in enumerate(vecs)])

    def search(self, query: str, k: int = 3) -> list[tuple[Passage, float]]:
        v = self.model.encode([query])["dense_vecs"][0]
        hits = self.client.search(self.collection, query_vector=v.tolist(), limit=k)
        # Map cosine (0..1) onto the BM25-style threshold scale used by answer().
        return [(self.passages[h.payload["i"]], h.score * 5) for h in hits]


@lru_cache
def get_retriever():
    passages: list[Passage] = []
    for path in sorted(get_settings().education_dir.glob("*.md")):
        passages.extend(parse_doc(path))
    if os.environ.get("NUTRICARE_RAG_BACKEND") == "qdrant":
        return QdrantRetriever(passages)
    return BM25Retriever(passages)


def list_topics() -> list[dict]:
    seen: dict[str, dict] = {}
    for p in get_retriever().passages:
        seen.setdefault(p.doc_id, {"id": p.doc_id, "title": p.title, "audience": list(p.audience), "source": p.source, "reviewer": p.reviewer, "version": p.version})
    return list(seen.values())


def _citation(i: int, p: Passage) -> dict:
    return {"ref": i, "doc_id": p.doc_id, "title": p.title, "section": p.section, "source": p.source,
            "source_url": p.source_url, "version": p.version, "reviewer": p.reviewer}


def answer(question: str, k: int = 3) -> dict:
    hits = [(p, s) for p, s in get_retriever().search(question, k) if s >= MIN_SCORE]
    if not hits:
        return {
            "answer": "I don't have approved information on that topic. Your dietitian or clinician is the best person to ask.",
            "citations": [], "grounded": False, "source": "no_retrieval_match",
        }
    citations = [_citation(i + 1, p) for i, (p, _) in enumerate(hits)]
    template = " ".join(f"{p.text} [{i + 1}]" for i, (p, _) in enumerate(hits[:2]))
    client = LLMClient()
    if client.enabled:
        system, prompt_id = load_prompt("education_answer_v1")
        ctx = "\n\n".join(f"[{i + 1}] {p.title} - {p.section}: {p.text}" for i, (p, _) in enumerate(hits))
        text = client.complete(system, f"Passages:\n{ctx}\n\nQuestion: {question}")
        if text and text.strip() != "NO_ANSWER":
            refs = {int(r) for r in re.findall(r"\[(\d+)\]", text)}
            issues = guard_text(text, forbidden_terms=set(), allow_numbers=True)
            # Grounding check: must cite, and only cite passages that exist.
            if refs and refs <= set(range(1, len(hits) + 1)) and not issues:
                return {"answer": text, "citations": citations, "grounded": True, "source": f"{client.model_id}:{prompt_id}"}
    return {"answer": template, "citations": citations, "grounded": True, "source": "extractive:bm25"}
