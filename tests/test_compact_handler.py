"""Tests for compact request detection and modification."""

import os
import pytest
import tempfile
from unittest.mock import patch

from src.conversion.compact_handler import (
    COMPACT_PROMPT_PREFIX,
    ADDITIONAL_INSTRUCTIONS_MARKER,
    FALLBACK_COMPACT_MODEL,
    get_compact_model,
    extract_text_from_content,
    is_compact_request,
    extract_additional_instructions,
    load_custom_compact_prompt,
    create_modified_message,
    modify_compact_request,
)


class TestExtractTextFromContent:
    """Tests for extract_text_from_content function."""

    def test_string_content(self):
        """String content is returned directly."""
        result = extract_text_from_content("Hello world")
        assert result == "Hello world"

    def test_list_content_with_text_block(self):
        """First text block is extracted from list content."""
        content = [
            {"type": "text", "text": "First text"},
            {"type": "text", "text": "Second text"},
        ]
        result = extract_text_from_content(content)
        assert result == "First text"

    def test_list_content_with_non_text_first(self):
        """Text block is found even if not first in list."""
        content = [
            {"type": "image", "source": {"data": "base64..."}},
            {"type": "text", "text": "The text"},
        ]
        result = extract_text_from_content(content)
        assert result == "The text"

    def test_list_content_no_text(self):
        """Returns None if no text block found."""
        content = [
            {"type": "image", "source": {"data": "base64..."}},
        ]
        result = extract_text_from_content(content)
        assert result is None

    def test_empty_list(self):
        """Returns None for empty list."""
        result = extract_text_from_content([])
        assert result is None

    def test_none_content(self):
        """Returns None for None content."""
        result = extract_text_from_content(None)
        assert result is None


class TestIsCompactRequest:
    """Tests for is_compact_request function."""

    def test_compact_request_string_content(self):
        """Detects compact request with string content."""
        messages = [
            {"role": "user", "content": "Hello"},
            {"role": "assistant", "content": "Hi there"},
            {"role": "user", "content": f"{COMPACT_PROMPT_PREFIX} paying close attention..."},
        ]
        assert is_compact_request(messages) is True

    def test_compact_request_list_content(self):
        """Detects compact request with list content."""
        messages = [
            {"role": "user", "content": [
                {"type": "text", "text": f"{COMPACT_PROMPT_PREFIX} paying close attention..."}
            ]},
        ]
        assert is_compact_request(messages) is True

    def test_not_compact_request(self):
        """Returns False for non-compact requests."""
        messages = [
            {"role": "user", "content": "Help me write a function"},
        ]
        assert is_compact_request(messages) is False

    def test_compact_in_middle_not_detected(self):
        """Only checks the last user message."""
        messages = [
            {"role": "user", "content": f"{COMPACT_PROMPT_PREFIX}..."},
            {"role": "assistant", "content": "Summary"},
            {"role": "user", "content": "Now help me with something else"},
        ]
        assert is_compact_request(messages) is False

    def test_empty_messages(self):
        """Returns False for empty messages list."""
        assert is_compact_request([]) is False

    def test_no_user_messages(self):
        """Returns False if no user messages."""
        messages = [
            {"role": "assistant", "content": "I can help"},
        ]
        assert is_compact_request(messages) is False


class TestExtractAdditionalInstructions:
    """Tests for extract_additional_instructions function."""

    def test_extracts_additional_instructions(self):
        """Extracts text after 'Additional Instructions:' marker."""
        text = f"""{COMPACT_PROMPT_PREFIX}...

Some content here.

{ADDITIONAL_INSTRUCTIONS_MARKER}
Follow these rules carefully.
Be thorough."""

        result = extract_additional_instructions(text)
        assert result.startswith(ADDITIONAL_INSTRUCTIONS_MARKER)
        assert "Follow these rules carefully" in result
        assert "Be thorough" in result

    def test_no_additional_instructions(self):
        """Returns empty string if no marker found."""
        text = f"{COMPACT_PROMPT_PREFIX} without additional instructions."
        result = extract_additional_instructions(text)
        assert result == ""

    def test_empty_after_marker(self):
        """Handles empty content after marker."""
        text = f"Content\n{ADDITIONAL_INSTRUCTIONS_MARKER}"
        result = extract_additional_instructions(text)
        assert result == ADDITIONAL_INSTRUCTIONS_MARKER


class TestLoadCustomCompactPrompt:
    """Tests for load_custom_compact_prompt function."""

    def test_loads_custom_prompt(self):
        """Loads prompt from file when it exists."""
        with tempfile.NamedTemporaryFile(mode='w', suffix='.md', delete=False) as f:
            f.write("My custom compact prompt\nWith multiple lines.")
            temp_path = f.name

        try:
            with patch('src.conversion.compact_handler.CUSTOM_COMPACT_PATH', temp_path):
                result = load_custom_compact_prompt()
                assert result == "My custom compact prompt\nWith multiple lines."
        finally:
            os.unlink(temp_path)

    def test_returns_none_if_file_not_found(self):
        """Returns None if custom prompt file doesn't exist."""
        with patch('src.conversion.compact_handler.CUSTOM_COMPACT_PATH', '/nonexistent/path/compact.md'):
            result = load_custom_compact_prompt()
            assert result is None

    def test_returns_none_for_empty_file(self):
        """Returns None if file is empty."""
        with tempfile.NamedTemporaryFile(mode='w', suffix='.md', delete=False) as f:
            f.write("")
            temp_path = f.name

        try:
            with patch('src.conversion.compact_handler.CUSTOM_COMPACT_PATH', temp_path):
                result = load_custom_compact_prompt()
                assert result is None
        finally:
            os.unlink(temp_path)


class TestCreateModifiedMessage:
    """Tests for create_modified_message function."""

    def test_modifies_string_content(self):
        """Replaces string content with new text."""
        message = {"role": "user", "content": "Original text"}
        result = create_modified_message(message, "New text")
        assert result["role"] == "user"
        assert result["content"] == "New text"

    def test_modifies_list_content(self):
        """Replaces first text block in list content."""
        message = {
            "role": "user",
            "content": [
                {"type": "text", "text": "Original text"},
                {"type": "image", "source": {"data": "..."}},
            ]
        }
        result = create_modified_message(message, "New text")
        assert result["role"] == "user"
        assert result["content"][0]["text"] == "New text"
        assert result["content"][1]["type"] == "image"

    def test_preserves_other_fields(self):
        """Preserves other message fields like cache_control."""
        message = {
            "role": "user",
            "content": "Original",
            "cache_control": {"type": "ephemeral"},
        }
        result = create_modified_message(message, "New")
        assert result["cache_control"] == {"type": "ephemeral"}


class TestModifyCompactRequest:
    """Tests for modify_compact_request function."""

    def test_modifies_with_custom_prompt(self):
        """Modifies request when custom prompt is available."""
        custom_prompt = "Custom summary instructions"
        original_text = f"""{COMPACT_PROMPT_PREFIX} paying close attention...

Default instructions here.

{ADDITIONAL_INSTRUCTIONS_MARKER}
follow compact-instructions.md"""

        request_body = {
            "model": "claude-3-opus",
            "messages": [
                {"role": "user", "content": original_text},
            ],
            "max_tokens": 8000,
        }

        with tempfile.NamedTemporaryFile(mode='w', suffix='.md', delete=False) as f:
            f.write(custom_prompt)
            temp_path = f.name

        try:
            with patch('src.conversion.compact_handler.CUSTOM_COMPACT_PATH', temp_path):
                result = modify_compact_request(request_body)

                # Check message was modified
                modified_text = result["messages"][0]["content"]
                assert modified_text.startswith(custom_prompt)
                assert ADDITIONAL_INSTRUCTIONS_MARKER in modified_text
                assert "follow compact-instructions.md" in modified_text

                # Check model was upgraded (uses cached opus or fallback)
                assert result["model"] == get_compact_model()
                # Check other fields preserved
                assert result["max_tokens"] == 8000
        finally:
            os.unlink(temp_path)

    def test_no_modification_without_custom_file(self):
        """Model is still upgraded even when no custom file exists."""
        request_body = {
            "model": "claude-3-opus",
            "messages": [
                {"role": "user", "content": f"{COMPACT_PROMPT_PREFIX}..."},
            ],
        }

        with patch('src.conversion.compact_handler.CUSTOM_COMPACT_PATH', '/nonexistent/path'):
            result = modify_compact_request(request_body)
            # Model should be upgraded even without custom prompt
            assert result["model"] == get_compact_model()
            # Messages should be unchanged (no custom prompt to apply)
            assert result["messages"] == request_body["messages"]

    def test_modifies_list_content(self):
        """Modifies request with list content format."""
        custom_prompt = "Custom prompt"
        request_body = {
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": f"{COMPACT_PROMPT_PREFIX}..."},
                    ]
                },
            ],
        }

        with tempfile.NamedTemporaryFile(mode='w', suffix='.md', delete=False) as f:
            f.write(custom_prompt)
            temp_path = f.name

        try:
            with patch('src.conversion.compact_handler.CUSTOM_COMPACT_PATH', temp_path):
                result = modify_compact_request(request_body)
                modified_text = result["messages"][0]["content"][0]["text"]
                assert modified_text.startswith(custom_prompt)
        finally:
            os.unlink(temp_path)
