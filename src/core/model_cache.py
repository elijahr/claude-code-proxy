"""
Dynamic model cache for tracking Claude model versions.

Tracks the latest model versions seen in requests and persists them
to ~/.claude/model-cache.json for use across sessions.
"""

import json
import os
import re
from typing import Optional, Dict

from src.core.logging import logger

# Cache file location
MODEL_CACHE_PATH = os.path.expanduser("~/.claude/model-cache.json")

# Model family patterns
MODEL_PATTERNS = {
    "opus": re.compile(r"claude.*opus", re.IGNORECASE),
    "sonnet": re.compile(r"claude.*sonnet", re.IGNORECASE),
    "haiku": re.compile(r"claude.*haiku", re.IGNORECASE),
}


class ModelCache:
    """Manages a cache of Claude model versions."""

    def __init__(self):
        self._cache: Dict[str, str] = {}
        self._load_cache()

    def _load_cache(self) -> None:
        """Load cached model mappings from disk."""
        try:
            if os.path.exists(MODEL_CACHE_PATH):
                with open(MODEL_CACHE_PATH, 'r', encoding='utf-8') as f:
                    self._cache = json.load(f)
                    logger.info(f"Loaded model cache: {self._cache}")
            else:
                logger.debug("No model cache file found, starting fresh")
                self._cache = {}
        except (json.JSONDecodeError, IOError) as e:
            logger.warning(f"Failed to load model cache: {e}")
            self._cache = {}

    def _save_cache(self) -> None:
        """Persist cache to disk."""
        try:
            # Ensure directory exists
            cache_dir = os.path.dirname(MODEL_CACHE_PATH)
            if cache_dir and not os.path.exists(cache_dir):
                os.makedirs(cache_dir, exist_ok=True)

            with open(MODEL_CACHE_PATH, 'w', encoding='utf-8') as f:
                json.dump(self._cache, f, indent=2)
            logger.debug(f"Saved model cache: {self._cache}")
        except IOError as e:
            logger.warning(f"Failed to save model cache: {e}")

    def _get_model_family(self, model_name: str) -> Optional[str]:
        """
        Determine which model family a model name belongs to.

        Args:
            model_name: Full model name like "claude-opus-4-5-20251101"

        Returns:
            "opus", "sonnet", "haiku", or None if not recognized
        """
        for family, pattern in MODEL_PATTERNS.items():
            if pattern.search(model_name):
                return family
        return None

    def track_model(self, model_name: str) -> bool:
        """
        Track a model version seen in a request.

        If this is a newer/different version than what's cached,
        update the cache.

        Args:
            model_name: The model name from the request

        Returns:
            True if the cache was updated, False otherwise
        """
        if not model_name:
            return False

        family = self._get_model_family(model_name)
        if not family:
            logger.debug(f"Model '{model_name}' does not match known families")
            return False

        current = self._cache.get(family)
        if current != model_name:
            logger.info(f"Updating model cache: {family} = '{model_name}' (was '{current}')")
            self._cache[family] = model_name
            self._save_cache()
            return True

        return False

    def get_model(self, family: str) -> Optional[str]:
        """
        Get the cached model version for a family.

        Args:
            family: "opus", "sonnet", or "haiku"

        Returns:
            The cached model name, or None if not cached
        """
        return self._cache.get(family)

    def get_opus_model(self) -> Optional[str]:
        """Get the cached opus model version."""
        return self.get_model("opus")

    def get_sonnet_model(self) -> Optional[str]:
        """Get the cached sonnet model version."""
        return self.get_model("sonnet")

    def get_haiku_model(self) -> Optional[str]:
        """Get the cached haiku model version."""
        return self.get_model("haiku")


# Global singleton instance
model_cache = ModelCache()
