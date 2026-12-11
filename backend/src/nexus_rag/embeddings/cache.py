"""Loads Hugging Face models from the local cache, and downloads only what is missing."""

from collections.abc import Callable
from typing import Any

from nexus_rag.logging import get_logger

log = get_logger(__name__)


def load_cached_first(load: Callable[[bool], Any], model: str) -> Any:
    """Call ``load(local_files_only)``, first without and then with network access.

    By default the libraries ask Hugging Face for updates first. Without an internet connection,
    their retries delay the start by minutes even if the model is cached.
    """
    try:
        return load(True)
    except (OSError, ValueError):
        log.info("downloading_model", model=model)
        return load(False)
