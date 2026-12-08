"""Shared setup for the command-line tools (python -m app.ingestion / retrieval / agent)."""

import logging


def setup_logging() -> None:
    """Show our warnings (e.g. "Retrying in 20s") indented; hide noisy third-party notices.

    Voyage downloads a tokenizer from Hugging Face to size its batches, and huggingface_hub
    warns about "unauthenticated requests", which doesn't matter for us.
    """
    logging.basicConfig(level=logging.WARNING, format="  %(message)s")
    logging.getLogger("huggingface_hub").setLevel(logging.ERROR)
