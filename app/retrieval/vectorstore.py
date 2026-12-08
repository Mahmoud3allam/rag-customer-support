"""The vector store: LangChain's bridge between text and our `chunks` table.

`PGVectorStore` does two jobs behind one call:
  add_documents(chunks)  -> asks Voyage for embeddings, then INSERTs rows into `chunks`
  similarity_search(q)   -> embeds the question, then runs `ORDER BY embedding <=> q`
Swift analogy: a type conforming to a `VectorStore` protocol; LangChain ships many
conforming types (Postgres, Chroma, Pinecone...) so the rest of the app doesn't care which.
"""

import os
from dataclasses import dataclass
from functools import lru_cache

from langchain_postgres import PGEngine, PGVectorStore
from langchain_postgres.v2.indexes import HNSWQueryOptions
from langchain_voyageai import VoyageAIEmbeddings

from app.core.config import CHUNKS_TABLE, EMBEDDING_DIMENSIONS, EMBEDDING_MODEL, get_settings

# Voyage downloads a tokenizer from Hugging Face to size its batches; hide the
# "unauthenticated requests" notice that prints, which doesn't matter for us.
os.environ.setdefault("HF_HUB_VERBOSITY", "error")

# Columns of `chunks` that LangChain should fill from each chunk's metadata dict.
# Anything else in metadata (format, section...) goes into the `langchain_metadata` JSON column.
METADATA_COLUMNS = ["tenant_id", "document_id", "source", "chunk_index", "page"]


@dataclass
class FilteredHNSWQueryOptions(HNSWQueryOptions):
    """Settings applied (`SET LOCAL`) to every search transaction.

    HNSW first collects the ~40 nearest chunks across ALL tenants and only then applies
    `WHERE tenant_id = ...`, so a small tenant could get fewer than k results, or none.
    pgvector 0.8's iterative scan keeps walking the index until enough rows pass the filter.
    (Supabase doesn't allow setting this database-wide, so we set it per query.)
    """

    def to_parameter(self) -> list[str]:
        return [*super().to_parameter(), "hnsw.iterative_scan = relaxed_order"]


@lru_cache(maxsize=1)
def get_embeddings() -> VoyageAIEmbeddings:
    """Voyage embedding client. It sends input_type='document' when embedding chunks and
    'query' when embedding questions: Voyage tunes the vectors for each side of a search."""
    settings = get_settings()
    return VoyageAIEmbeddings(
        model=EMBEDDING_MODEL,
        output_dimension=EMBEDDING_DIMENSIONS,
        voyage_api_key=settings.voyage_api_key,
        batch_size=64,  # texts per API request
    )


@lru_cache(maxsize=1)
def get_vector_store() -> PGVectorStore:
    """The shared vector store over the `chunks` table (created by our migration, not LangChain)."""
    engine = PGEngine.from_connection_string(url=get_settings().database_url)
    return PGVectorStore.create_sync(
        engine=engine,
        embedding_service=get_embeddings(),
        table_name=CHUNKS_TABLE,
        metadata_columns=METADATA_COLUMNS,
        index_query_options=FilteredHNSWQueryOptions(),
    )
