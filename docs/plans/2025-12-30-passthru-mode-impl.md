# Implementation Plan: Passthru Mode with Compact Request Modification

## Overview

Sequential implementation of passthru mode. Each task builds on the previous.

## Prerequisites

- Python 3.9+
- httpx library (for async HTTP client)

## Task 1: Add httpx Dependency

**File**: `requirements.txt`

**Action**: Add httpx for async HTTP requests

```
httpx>=0.25.0
```

**Verification**: `pip install -r requirements.txt` succeeds

---

## Task 2: Modify Config for Passthru Mode

**File**: `src/core/config.py`

**Changes**:

1. Remove the ValueError when OPENAI_API_KEY is not set
2. Add `passthru_mode` property
3. Update startup message

**Before**:
```python
def __init__(self):
    self.openai_api_key = os.environ.get("OPENAI_API_KEY")
    if not self.openai_api_key:
        raise ValueError("OPENAI_API_KEY not found in environment variables")
```

**After**:
```python
def __init__(self):
    self.openai_api_key = os.environ.get("OPENAI_API_KEY")
    # No longer required - if not set, passthru mode is enabled

@property
def passthru_mode(self) -> bool:
    """Returns True if passthru mode is enabled (no OPENAI_API_KEY)."""
    return self.openai_api_key is None
```

**Verification**: Server starts without OPENAI_API_KEY set

---

## Task 3: Create Compact Request Handler

**File**: `src/conversion/compact_handler.py` (new file)

**Functions to implement**:

### 3.1 `is_compact_request(messages: List[dict]) -> bool`

Detection logic:
1. Find the last message with `role == "user"`
2. Extract text content (handle string or list of content blocks)
3. Check if text starts with `"Your task is to create a detailed summary of the conversation so far"`

```python
COMPACT_PROMPT_PREFIX = "Your task is to create a detailed summary of the conversation so far"

def is_compact_request(messages: List[dict]) -> bool:
    """Check if the request is a compact/summarization request."""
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
```

### 3.2 `extract_text_from_content(content) -> Optional[str]`

Handle both string and list content formats:

```python
def extract_text_from_content(content) -> Optional[str]:
    """Extract text from message content (string or list of blocks)."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        for block in content:
            if isinstance(block, dict) and block.get("type") == "text":
                return block.get("text")
    return None
```

### 3.3 `extract_additional_instructions(original_text: str) -> str`

```python
ADDITIONAL_INSTRUCTIONS_MARKER = "Additional Instructions:"

def extract_additional_instructions(original_text: str) -> str:
    """Extract 'Additional Instructions:' section from original prompt."""
    if ADDITIONAL_INSTRUCTIONS_MARKER in original_text:
        idx = original_text.index(ADDITIONAL_INSTRUCTIONS_MARKER)
        return original_text[idx:]  # Include the marker and everything after
    return ""
```

### 3.4 `load_custom_compact_prompt() -> Optional[str]`

```python
CUSTOM_COMPACT_PATH = os.path.expanduser("~/.claude/commands/compact.md")

def load_custom_compact_prompt() -> Optional[str]:
    """Load custom compact prompt from ~/.claude/commands/compact.md."""
    try:
        if os.path.exists(CUSTOM_COMPACT_PATH):
            with open(CUSTOM_COMPACT_PATH, 'r', encoding='utf-8') as f:
                return f.read().strip()
    except Exception as e:
        logger.warning(f"Failed to read custom compact prompt: {e}")
    return None
```

### 3.5 `modify_compact_request(request_body: dict) -> dict`

```python
def modify_compact_request(request_body: dict) -> dict:
    """Modify compact request with custom prompt if available."""
    custom_prompt = load_custom_compact_prompt()
    if not custom_prompt:
        return request_body  # No modification

    messages = request_body.get("messages", [])
    modified_messages = list(messages)  # Shallow copy

    # Find and modify the last user message
    for i in range(len(modified_messages) - 1, -1, -1):
        message = modified_messages[i]
        if message.get("role") == "user":
            content = message.get("content")
            original_text = extract_text_from_content(content)

            if original_text and original_text.startswith(COMPACT_PROMPT_PREFIX):
                # Extract additional instructions
                additional = extract_additional_instructions(original_text)

                # Build new prompt
                if additional:
                    new_text = f"{custom_prompt}\n\n{additional}"
                else:
                    new_text = custom_prompt

                # Create modified message
                modified_messages[i] = create_modified_message(message, new_text)
                break

    return {**request_body, "messages": modified_messages}
```

### 3.6 `create_modified_message(original_message: dict, new_text: str) -> dict`

```python
def create_modified_message(original_message: dict, new_text: str) -> dict:
    """Create a modified message with new text content."""
    content = original_message.get("content")

    if isinstance(content, str):
        return {**original_message, "content": new_text}

    if isinstance(content, list):
        # Find and replace the text block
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
```

**Verification**: Unit tests pass for detection and modification logic

---

## Task 4: Create Passthru Client

**File**: `src/core/passthru_client.py` (new file)

**Implementation**:

```python
import httpx
import json
from typing import Dict, Any, AsyncGenerator, Union, Optional
from fastapi import HTTPException

from src.core.logging import logger

class AnthropicPassthruClient:
    """Async client for forwarding requests to Anthropic API."""

    ANTHROPIC_API_URL = "https://api.anthropic.com/v1/messages"

    def __init__(self, timeout: int = 600):
        self.timeout = timeout

    def _get_forwarded_headers(self, original_headers: dict) -> dict:
        """Extract headers to forward to Anthropic API."""
        forward_headers = {}

        # Headers to forward
        forward_keys = [
            "authorization",
            "anthropic-version",
            "anthropic-beta",
            "content-type",
        ]

        for key in forward_keys:
            if key in original_headers:
                forward_headers[key] = original_headers[key]

        # Ensure content-type is set
        if "content-type" not in forward_headers:
            forward_headers["content-type"] = "application/json"

        return forward_headers

    async def forward_request(
        self,
        request_body: dict,
        headers: dict,
    ) -> dict:
        """Forward non-streaming request to Anthropic API."""
        forward_headers = self._get_forwarded_headers(headers)

        async with httpx.AsyncClient(timeout=self.timeout) as client:
            try:
                response = await client.post(
                    self.ANTHROPIC_API_URL,
                    json=request_body,
                    headers=forward_headers,
                )

                if response.status_code >= 400:
                    error_body = response.json() if response.content else {"error": "Unknown error"}
                    raise HTTPException(
                        status_code=response.status_code,
                        detail=error_body
                    )

                return response.json()

            except httpx.TimeoutException:
                raise HTTPException(status_code=504, detail="Request to Anthropic API timed out")
            except httpx.RequestError as e:
                raise HTTPException(status_code=502, detail=f"Failed to connect to Anthropic API: {str(e)}")

    async def forward_request_stream(
        self,
        request_body: dict,
        headers: dict,
    ) -> AsyncGenerator[str, None]:
        """Forward streaming request to Anthropic API."""
        forward_headers = self._get_forwarded_headers(headers)

        async with httpx.AsyncClient(timeout=self.timeout) as client:
            try:
                async with client.stream(
                    "POST",
                    self.ANTHROPIC_API_URL,
                    json=request_body,
                    headers=forward_headers,
                ) as response:
                    if response.status_code >= 400:
                        # Read error body
                        error_content = await response.aread()
                        try:
                            error_body = json.loads(error_content)
                        except:
                            error_body = {"error": error_content.decode()}
                        raise HTTPException(
                            status_code=response.status_code,
                            detail=error_body
                        )

                    # Stream SSE events
                    async for line in response.aiter_lines():
                        if line:
                            yield line

            except httpx.TimeoutException:
                raise HTTPException(status_code=504, detail="Request to Anthropic API timed out")
            except httpx.RequestError as e:
                raise HTTPException(status_code=502, detail=f"Failed to connect to Anthropic API: {str(e)}")
```

**Verification**: Client can make requests to Anthropic API (manual test)

---

## Task 5: Modify Endpoints for Passthru Mode

**File**: `src/api/endpoints.py`

**Changes**:

### 5.1 Add imports

```python
from src.conversion.compact_handler import is_compact_request, modify_compact_request
from src.core.passthru_client import AnthropicPassthruClient
```

### 5.2 Initialize passthru client conditionally

```python
# Initialize clients based on mode
if config.passthru_mode:
    passthru_client = AnthropicPassthruClient(timeout=config.request_timeout)
    openai_client = None
else:
    passthru_client = None
    openai_client = OpenAIClient(...)
```

### 5.3 Add helper to extract headers

```python
def extract_anthropic_headers(headers) -> dict:
    """Extract relevant headers for Anthropic API forwarding."""
    result = {}
    header_keys = ["authorization", "anthropic-version", "anthropic-beta", "content-type"]
    for key in header_keys:
        value = headers.get(key)
        if value:
            result[key] = value
    return result
```

### 5.4 Add passthru handler

```python
async def handle_passthru_request(
    request: ClaudeMessagesRequest,
    http_request: Request,
) -> Union[JSONResponse, StreamingResponse]:
    """Handle request in passthru mode."""
    # Convert Pydantic model to dict
    request_body = request.model_dump(exclude_none=True)

    # Check for compact request and modify if needed
    if is_compact_request(request_body.get("messages", [])):
        logger.info("Detected compact request, applying custom prompt")
        request_body = modify_compact_request(request_body)

    # Extract headers to forward
    headers = extract_anthropic_headers(http_request.headers)

    if request.stream:
        # Streaming response
        return StreamingResponse(
            passthru_client.forward_request_stream(request_body, headers),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
            },
        )
    else:
        # Non-streaming response
        response = await passthru_client.forward_request(request_body, headers)
        return JSONResponse(content=response)
```

### 5.5 Modify create_message endpoint

```python
@router.post("/v1/messages")
async def create_message(request: ClaudeMessagesRequest, http_request: Request, _: None = Depends(validate_api_key)):
    try:
        # Check for passthru mode
        if config.passthru_mode:
            return await handle_passthru_request(request, http_request)

        # Existing OpenAI conversion logic...
```

**Verification**: Requests are forwarded correctly in passthru mode

---

## Task 6: Update Main Startup Messages

**File**: `src/main.py`

**Changes**: Update startup messages to indicate mode

```python
if config.passthru_mode:
    print("Mode: PASSTHRU (forwarding to Anthropic API)")
    print("   Custom compact prompt: ~/.claude/commands/compact.md")
else:
    print("Mode: CONVERSION (converting to OpenAI API)")
    print(f"   OpenAI Base URL: {config.openai_base_url}")
    print(f"   Big Model (opus): {config.big_model}")
    ...
```

**Verification**: Startup messages correctly indicate mode

---

## Task 7: Write Unit Tests

**File**: `tests/test_compact_handler.py` (new file)

**Test cases**:

1. `test_is_compact_request_string_content` - Detect compact request with string content
2. `test_is_compact_request_list_content` - Detect compact request with list content
3. `test_is_not_compact_request` - Non-compact requests return False
4. `test_extract_additional_instructions` - Correctly extracts additional instructions
5. `test_modify_compact_request_with_custom_prompt` - Modifies request correctly
6. `test_modify_compact_request_no_custom_file` - Returns unmodified when no custom file

**Verification**: All tests pass

---

## Task 8: Integration Testing

**Manual verification steps**:

1. Start proxy without OPENAI_API_KEY
2. Verify startup message shows passthru mode
3. Create `~/.claude/commands/compact.md` with custom prompt
4. Make a test compact request
5. Verify the custom prompt is used

---

## Dependency Order

```
Task 1 (httpx) → Task 2 (config) → Task 3 (compact handler) → Task 4 (client) → Task 5 (endpoints) → Task 6 (main) → Task 7 (tests)
```

All tasks are sequential - each builds on the previous.

## Interface Contracts

### Between Config and Endpoints

```python
config.passthru_mode: bool  # True when OPENAI_API_KEY is not set
```

### Between Compact Handler and Endpoints

```python
is_compact_request(messages: List[dict]) -> bool
modify_compact_request(request_body: dict) -> dict
```

### Between Passthru Client and Endpoints

```python
passthru_client.forward_request(request_body: dict, headers: dict) -> dict
passthru_client.forward_request_stream(request_body: dict, headers: dict) -> AsyncGenerator[str, None]
```
