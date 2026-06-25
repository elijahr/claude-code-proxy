"""Tests for the dynamic model cache."""

import json
import os
import tempfile
import pytest
from unittest.mock import patch

from src.core.model_cache import ModelCache, MODEL_CACHE_PATH


class TestModelCache:
    """Tests for ModelCache class."""

    def test_get_model_family_opus(self):
        """Correctly identifies opus models."""
        cache = ModelCache()
        assert cache._get_model_family("claude-opus-4-5-20251101") == "opus"
        assert cache._get_model_family("claude-3-opus-20240229") == "opus"
        assert cache._get_model_family("claude-opus-4-20250514") == "opus"

    def test_get_model_family_sonnet(self):
        """Correctly identifies sonnet models."""
        cache = ModelCache()
        assert cache._get_model_family("claude-sonnet-4-20250514") == "sonnet"
        assert cache._get_model_family("claude-3-5-sonnet-20241022") == "sonnet"

    def test_get_model_family_haiku(self):
        """Correctly identifies haiku models."""
        cache = ModelCache()
        assert cache._get_model_family("claude-haiku-4-5-20251001") == "haiku"
        assert cache._get_model_family("claude-3-5-haiku-20241022") == "haiku"

    def test_get_model_family_unknown(self):
        """Returns None for unknown model families."""
        cache = ModelCache()
        assert cache._get_model_family("gpt-4o") is None
        assert cache._get_model_family("some-random-model") is None

    def test_track_model_updates_cache(self):
        """Tracking a model updates the cache."""
        with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False) as f:
            json.dump({}, f)
            temp_path = f.name

        try:
            with patch('src.core.model_cache.MODEL_CACHE_PATH', temp_path):
                cache = ModelCache()

                # Track an opus model
                updated = cache.track_model("claude-opus-4-5-20251101")
                assert updated is True
                assert cache.get_opus_model() == "claude-opus-4-5-20251101"

                # Track same model again - should not update
                updated = cache.track_model("claude-opus-4-5-20251101")
                assert updated is False

                # Track a different opus model - should update
                updated = cache.track_model("claude-opus-4-20250514")
                assert updated is True
                assert cache.get_opus_model() == "claude-opus-4-20250514"
        finally:
            os.unlink(temp_path)

    def test_track_model_persists_to_disk(self):
        """Tracking a model persists it to disk."""
        with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False) as f:
            json.dump({}, f)
            temp_path = f.name

        try:
            with patch('src.core.model_cache.MODEL_CACHE_PATH', temp_path):
                cache = ModelCache()
                cache.track_model("claude-opus-4-5-20251101")
                cache.track_model("claude-sonnet-4-20250514")

                # Read the file and verify
                with open(temp_path, 'r') as f:
                    saved = json.load(f)
                    assert saved["opus"] == "claude-opus-4-5-20251101"
                    assert saved["sonnet"] == "claude-sonnet-4-20250514"
        finally:
            os.unlink(temp_path)

    def test_load_cache_from_disk(self):
        """Cache is loaded from disk on init."""
        with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False) as f:
            json.dump({
                "opus": "claude-opus-4-5-20251101",
                "haiku": "claude-haiku-4-5-20251001"
            }, f)
            temp_path = f.name

        try:
            with patch('src.core.model_cache.MODEL_CACHE_PATH', temp_path):
                cache = ModelCache()
                assert cache.get_opus_model() == "claude-opus-4-5-20251101"
                assert cache.get_haiku_model() == "claude-haiku-4-5-20251001"
                assert cache.get_sonnet_model() is None
        finally:
            os.unlink(temp_path)

    def test_handles_missing_cache_file(self):
        """Handles missing cache file gracefully."""
        with patch('src.core.model_cache.MODEL_CACHE_PATH', '/nonexistent/path/cache.json'):
            cache = ModelCache()
            assert cache.get_opus_model() is None
            assert cache.get_sonnet_model() is None
            assert cache.get_haiku_model() is None

    def test_handles_corrupt_cache_file(self):
        """Handles corrupt cache file gracefully."""
        with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False) as f:
            f.write("not valid json {{{")
            temp_path = f.name

        try:
            with patch('src.core.model_cache.MODEL_CACHE_PATH', temp_path):
                cache = ModelCache()
                # Should start with empty cache
                assert cache.get_opus_model() is None
        finally:
            os.unlink(temp_path)

    def test_track_empty_model_name(self):
        """Tracking empty model name does nothing."""
        cache = ModelCache()
        assert cache.track_model("") is False
        assert cache.track_model(None) is False
