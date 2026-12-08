"""Retriever: question -> the most relevant chunks for ONE tenant.

Two stages, the standard "retrieve then rerank" pattern:

1. Vector search (recall): embed the question, take the FETCH_K nearest chunks by cosine
   distance. Fast, thanks to the HNSW index, but approximate: the question and each chunk
   were embedded separately, so subtle relevance is missed.
2. Rerank (precision): Voyage's reranker reads the question and each candidate TOGETHER
   (a "cross-encoder") and scores how well that chunk answers the question. Too slow for
   millions of chunks, perfect for 20. Keep the best TOP_K.

Swift analogy: stage 1 is a cheap `filter` over a huge array; stage 2 is an expensive
`sorted(by:)` you can only afford on the short list.
"""

from dataclasses import dataclass
from functools import lru_cache
from uuid import UUID

from langchain_core.documents import Document
from langchain_voyageai import VoyageAIRerank

from app.core.config import RERANK_MODEL, RETRIEVE_FETCH_K, RETRIEVE_TOP_K, get_settings
from app.retrieval.resilience import acall_with_retry
from app.retrieval.vectorstore import get_vector_store


@dataclass(frozen=True)
class RetrievedChunk:
    content: str
    source: str
    section: str | None
    chunk_index: int
    page: int | None
    distance: float           # cosine distance from the question: 0 = same meaning
    vector_rank: int          # 1-based position after vector search
    relevance: float | None   # reranker score 0..1 (None if reranking was off)

    @property
    def citation_label(self) -> str:
        """Human-readable location, e.g. 'refund-policy.md › Refund timing' or 'guide.pdf, p. 3'."""
        label = self.source
        if self.page:
            label += f", p. {self.page}"
        if self.section:
            label += f" › {self.section.split(' > ')[-1]}"
        return label


@lru_cache(maxsize=4)
def get_reranker(top_k: int = RETRIEVE_TOP_K) -> VoyageAIRerank:
    return VoyageAIRerank(model=RERANK_MODEL, top_k=top_k,
                          voyage_api_key=get_settings().voyage_api_key)


async def aretrieve(
    tenant_id: UUID,
    query: str,
    top_k: int = RETRIEVE_TOP_K,
    fetch_k: int = RETRIEVE_FETCH_K,
    rerank: bool = True,
) -> list[RetrievedChunk]:
    """Best `top_k` chunks for `query`, only from this tenant's documents."""
    store = get_vector_store()
    # Stage 1. The tenant filter is the data-isolation guarantee: it becomes
    # `WHERE tenant_id = :id` in SQL, so other clients' chunks can never come back.
    pairs = await acall_with_retry(lambda: store.asimilarity_search_with_score(
        query, k=fetch_k, filter={"tenant_id": str(tenant_id)},
    ))
    if not pairs:
        return []

    candidates = [
        _to_chunk(doc, distance, rank, relevance=None)
        for rank, (doc, distance) in enumerate(pairs, start=1)
    ]
    if not rerank:
        return candidates[:top_k]

    # Stage 2. The reranker returns copies of the documents, best first, with a score.
    documents = [doc for doc, _ in pairs]
    reranked = await acall_with_retry(
        lambda: get_reranker(top_k).acompress_documents(documents, query)
    )
    by_key = {(c.source, c.chunk_index): c for c in candidates}
    results = []
    for doc in reranked:
        original = by_key[(doc.metadata["source"], doc.metadata["chunk_index"])]
        results.append(_to_chunk(doc, original.distance, original.vector_rank,
                                 relevance=doc.metadata["relevance_score"]))
    return results


def _to_chunk(doc: Document, distance: float, rank: int, relevance: float | None) -> RetrievedChunk:
    meta = doc.metadata
    return RetrievedChunk(
        content=doc.page_content,
        source=meta["source"],
        section=meta.get("section"),
        chunk_index=meta["chunk_index"],
        page=meta.get("page"),
        distance=float(distance),
        vector_rank=rank,
        relevance=relevance,
    )
