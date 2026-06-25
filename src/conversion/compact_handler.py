"""
Compact request detection and modification for passthru mode.

This module handles detection of Claude Code's compact/summarization requests
and optionally replaces the prompt with a custom one from ~/.claude/commands/compact.md.
"""

import os
from typing import List, Optional, Any

from src.core.logging import logger
from src.core.model_cache import model_cache

# Compact request detection
COMPACT_PROMPT_PREFIX = "Your task is to create a detailed summary of the conversation so far"

# Additional instructions marker in original prompt
ADDITIONAL_INSTRUCTIONS_MARKER = "Additional Instructions:"

# Path to custom compact prompt file
CUSTOM_COMPACT_PATH = os.path.expanduser("~/.claude/commands/compact.md")

# Fallback model if no opus model has been cached yet
FALLBACK_COMPACT_MODEL = "claude-opus-4-20250514"


def get_compact_model() -> str:
    """
    Get the model to use for compact requests.

    Returns the cached opus model if available, otherwise falls back
    to a default.
    """
    cached_opus = model_cache.get_opus_model()
    if cached_opus:
        return cached_opus
    logger.debug(f"No cached opus model, using fallback: {FALLBACK_COMPACT_MODEL}")
    return FALLBACK_COMPACT_MODEL


def extract_text_from_content(content: Any) -> Optional[str]:
    """
    Extract text from message content.

    Handles both string content and list of content blocks.

    Args:
        content: Message content (string or list of blocks)

    Returns:
        The first text content found, or None
    """
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        for block in content:
            if isinstance(block, dict) and block.get("type") == "text":
                text = block.get("text")
                if text:
                    return text
    return None


def is_compact_request(messages: List[dict]) -> bool:
    """
    Check if the request is a compact/summarization request.

    Detection is based on finding the last user message and checking
    if its text content starts with the compact prompt prefix.

    Args:
        messages: List of message dictionaries

    Returns:
        True if this is a compact request, False otherwise
    """
    if not messages:
        return False

    # Find the last user message
    for message in reversed(messages):
        if message.get("role") == "user":
            content = message.get("content")
            text = extract_text_from_content(content)
            if text and text.startswith(COMPACT_PROMPT_PREFIX):
                return True
            break  # Only check the last user message

    return False


def extract_additional_instructions(original_text: str) -> str:
    """
    Extract 'Additional Instructions:' section from original prompt.

    Args:
        original_text: The original compact prompt text

    Returns:
        The additional instructions section (including marker), or empty string
    """
    if ADDITIONAL_INSTRUCTIONS_MARKER in original_text:
        idx = original_text.index(ADDITIONAL_INSTRUCTIONS_MARKER)
        return original_text[idx:]  # Include the marker and everything after
    return ""


def load_custom_compact_prompt() -> Optional[str]:
    """
    Load custom compact prompt from ~/.claude/commands/compact.md.

    Returns:
        The custom prompt content, or None if file doesn't exist or can't be read
    """
    try:
        if os.path.exists(CUSTOM_COMPACT_PATH):
            with open(CUSTOM_COMPACT_PATH, 'r', encoding='utf-8') as f:
                content = f.read().strip()
                if content:
                    logger.info(f"Loaded custom compact prompt from {CUSTOM_COMPACT_PATH}")
                    return content
    except Exception as e:
        logger.warning(f"Failed to read custom compact prompt from {CUSTOM_COMPACT_PATH}: {e}")
    return None


def create_modified_message(original_message: dict, new_text: str) -> dict:
    """
    Create a modified message with new text content.

    Preserves the message structure (string or list content) while replacing
    the text content.

    Args:
        original_message: The original message dictionary
        new_text: The new text to use

    Returns:
        A new message dictionary with the modified content
    """
    content = original_message.get("content")

    if isinstance(content, str):
        return {**original_message, "content": new_text}

    if isinstance(content, list):
        # Find and replace the first text block
        modified_content = []
        text_replaced = False
        for block in content:
            if isinstance(block, dict) and block.get("type") == "text" and not text_replaced:
                modified_content.append({**block, "text": new_text})
                text_replaced = True
            else:
                modified_content.append(block)
        return {**original_message, "content": modified_content}

    return original_message


def modify_compact_request(request_body: dict) -> dict:
    """
    Modify compact request with custom prompt and upgraded model.

    Changes:
    1. If ~/.claude/commands/compact.md exists, replaces the compact prompt
       with its contents while preserving the 'Additional Instructions:' section.
    2. Upgrades the model to COMPACT_MODEL for better summary quality.

    Args:
        request_body: The original request body dictionary

    Returns:
        The modified request body with custom prompt and upgraded model
    """
    modified_body = dict(request_body)

    # Always upgrade the model for compact requests
    original_model = modified_body.get("model", "unknown")
    compact_model = get_compact_model()
    modified_body["model"] = compact_model
    logger.info(f"Upgraded compact model: {original_model} -> {compact_model}")

    # Try to load custom prompt
    custom_prompt = load_custom_compact_prompt()
    if not custom_prompt:
        logger.debug("No custom compact prompt found, using original prompt with upgraded model")
        return modified_body

    messages = modified_body.get("messages", [])
    modified_messages = list(messages)  # Shallow copy

    # Find and modify the last user message
    for i in range(len(modified_messages) - 1, -1, -1):
        message = modified_messages[i]
        if message.get("role") == "user":
            content = message.get("content")
            original_text = extract_text_from_content(content)

            if original_text and original_text.startswith(COMPACT_PROMPT_PREFIX):
                # Extract additional instructions from original
                additional = extract_additional_instructions(original_text)

                # Build new prompt
                if additional:
                    new_text = f"{custom_prompt}\n\n{additional}"
                else:
                    new_text = custom_prompt

                # Create modified message
                modified_messages[i] = create_modified_message(message, new_text)
                logger.info("Applied custom compact prompt to request")
                break

    modified_body["messages"] = modified_messages
    return modified_body
