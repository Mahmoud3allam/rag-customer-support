"""Ingestion CLI.

  python -m app.ingestion acme sample_data/acme --name "Acme Gadgets"   # ingest for real
  python -m app.ingestion acme sample_data/acme --dry-run               # chunk only: free
  python -m app.ingestion acme sample_data/acme --dry-run --chunk-size 300 --show 3
"""

import argparse
import logging
import os
import statistics
import sys
from pathlib import Path

# Voyage downloads a tokenizer from Hugging Face to size its batches; hide its
# "unauthenticated requests" notice, which doesn't matter for us.
os.environ.setdefault("HF_HUB_VERBOSITY", "error")

from app.core.config import CHUNK_OVERLAP, CHUNK_SIZE, ConfigError
from app.ingestion.pipeline import IngestResult, IngestStatus, find_files, ingest_folder, load_and_chunk


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="python -m app.ingestion", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("tenant", help="tenant slug, e.g. acme")
    parser.add_argument("folder", type=Path, help="folder of documents to ingest")
    parser.add_argument("--name", help="display name when creating a new tenant")
    parser.add_argument("--chunk-size", type=int, default=CHUNK_SIZE)
    parser.add_argument("--overlap", type=int, default=CHUNK_OVERLAP)
    parser.add_argument("--no-headings", action="store_true",
                        help="dry run only: split by size alone, ignoring headings")
    parser.add_argument("--dry-run", action="store_true",
                        help="load and chunk only: no database writes, no embedding cost")
    parser.add_argument("--show", type=int, default=0, metavar="N",
                        help="dry run: print the first N chunks in full")
    return parser.parse_args()


def dry_run(args: argparse.Namespace) -> int:
    """Show what chunking produces, without touching the database or Voyage."""
    chunks = []
    for path in find_files(args.folder):
        source = path.relative_to(args.folder).as_posix()
        file_chunks = load_and_chunk(path, source, args.chunk_size, args.overlap,
                                     respect_headings=not args.no_headings)
        print(f"  {len(file_chunks):>3} chunks  {source}")
        chunks.extend(file_chunks)
    if not chunks:
        print("No supported files found.")
        return 1

    sizes = [len(c.page_content) for c in chunks]
    print(f"\n{len(chunks)} chunks  |  size min {min(sizes)}, median "
          f"{int(statistics.median(sizes))}, max {max(sizes)} characters"
          f"  |  ~{sum(sizes) // 4:,} tokens to embed")
    for chunk in chunks[:args.show]:
        meta = {k: v for k, v in chunk.metadata.items() if k != "format"}
        print(f"\n{'─' * 70}\n{meta}  ({len(chunk.page_content)} chars)\n{'─' * 70}")
        print(chunk.page_content)
    return 0


def ingest(args: argparse.Namespace) -> int:
    # Imported here so --dry-run works even before the database/Voyage keys are set up.
    from app.db import repository
    from app.db.session import get_engine
    from app.retrieval.vectorstore import get_vector_store

    with get_engine().begin() as conn:
        tenant = repository.get_or_create_tenant(conn, args.tenant, args.name)
    print(f"Tenant: {tenant.name} ({tenant.slug})  |  chunk size {args.chunk_size}, "
          f"overlap {args.overlap}\n")

    def report(result: IngestResult) -> None:
        detail = f"{result.chunk_count} chunks" if result.chunk_count else result.status.value
        if result.error:
            detail += f": {result.error[:150]}"
        print(f"  {'✓' if result.status != IngestStatus.FAILED else '✗'} {result.source}  ({detail})")

    results = ingest_folder(tenant.id, args.folder, get_vector_store(),
                            args.chunk_size, args.overlap, on_result=report)
    total = sum(r.chunk_count for r in results)
    failed = sum(r.status == IngestStatus.FAILED for r in results)
    print(f"\nDone: {total} new chunks from {len(results)} files"
          + (f", {failed} failed" if failed else ""))
    return 1 if failed else 0


def main() -> int:
    args = parse_args()
    # Show the pipeline's warnings (e.g. "Retrying in 20s") indented under the file list.
    logging.basicConfig(level=logging.WARNING, format="      %(message)s")
    if not args.folder.is_dir():
        print(f"Not a folder: {args.folder}")
        return 1
    try:
        return dry_run(args) if args.dry_run else ingest(args)
    except (ConfigError, ValueError) as error:
        print(f"Error: {error}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
