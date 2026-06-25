# Design: Passthru Mode with Compact Request Modification

## Overview

Add a "passthru" mode to the Claude Code proxy that forwards requests to the real Anthropic API instead of converting them to OpenAI format. This mode enables request interception and modification before forwarding.

## Problem Statement

The current proxy only converts Claude API requests to OpenAI-compatible format. Users need the ability to:
1. Forward requests to the real Anthropic API (passthru mode)
2. Intercept and modify specific requests before forwarding
3. First use case: customize Claude Code's compact/summarization prompt

## Requirements

### Functional Requirements

1. **Passthru Mode Activation**: When `OPENAI_API_KEY` is not set, the proxy operates in passthru mode
2. **Request Forwarding**: Forward all requests to `https://api.anthropic.com/v1/messages`
3. **Auth Preservation**: Forward the original `Authorization` header as-is
4. **Header Preservation**: Forward all relevant headers (anthropic-beta, anthropic-version, etc.)
5. **Compact Request Detection**: Identify compact requests by detecting user messages starting with "Your task is to create a detailed summary of the conversation so far"
6. **Compact Prompt Customization**: Replace the compact prompt with contents from `~/.claude/commands/compact.md` if it exists
7. **Additional Instructions Preservation**: Parse and preserve the "Additional Instructions:" section from the original request

### Non-Functional Requirements

1. **Streaming Support**: Support both streaming and non-streaming responses
2. **Low Latency**: Minimal overhead for passthru (no unnecessary processing)
3. **Error Handling**: Proper error propagation from Anthropic API

## Architecture

### Mode Detection Flow

```
Request arrives at /v1/messages
    ↓
Config check: is passthru mode enabled?
    ├─ No (OPENAI_API_KEY set) → existing OpenAI conversion flow
    └─ Yes (OPENAI_API_KEY not set) → passthru flow
        ↓
    Is this a compact request?
        ├─ No → forward as-is
        └─ Yes → modify request, then forward
```

### New Components

#### 1. Config Changes (`src/core/config.py`)

Add `passthru_mode` property that returns `True` when `OPENAI_API_KEY` is not set:

```python
@property
def passthru_mode(self) -> bool:
    return self.openai_api_key is None
```

Modify `__init__` to not require `OPENAI_API_KEY`:
- Remove the ValueError when `OPENAI_API_KEY` is not set
- Instead, set `self.openai_api_key = None` and enable passthru mode

#### 2. Passthru Client (`src/core/passthru_client.py`)

New async HTTP client for forwarding to Anthropic API:

```python
class AnthropicPassthruClient:
    """Async client for forwarding requests to Anthropic API."""

    ANTHROPIC_API_URL = "https://api.anthropic.com/v1/messages"

    async def forward_request(
        self,
        request_body: dict,
        headers: dict,
        stream: bool = False
    ) -> Union[dict, AsyncGenerator[str, None]]:
        """Forward request to Anthropic API."""
```

Key behaviors:
- Uses `httpx.AsyncClient` for async HTTP
- Preserves Authorization header from original request
- Preserves anthropic-beta, anthropic-version headers
- Returns JSON for non-streaming, SSE chunks for streaming

#### 3. Compact Request Handler (`src/conversion/compact_handler.py`)

Module for detecting and modifying compact requests:

```python
COMPACT_PROMPT_PREFIX = "Your task is to create a detailed summary of the conversation so far"
ADDITIONAL_INSTRUCTIONS_MARKER = "Additional Instructions:"
CUSTOM_COMPACT_PATH = os.path.expanduser("~/.claude/commands/compact.md")

def is_compact_request(messages: List[dict]) -> bool:
    """Check if the request is a compact/summarization request."""

def modify_compact_request(request_body: dict) -> dict:
    """Modify compact request with custom prompt if available."""

def extract_additional_instructions(original_text: str) -> str:
    """Extract 'Additional Instructions:' section from original prompt."""
```

Detection logic:
1. Find the bottom-most user message (last message with role="user")
2. Get its content (handle both string and list formats)
3. Check if any text content starts with the compact prompt prefix

Modification logic:
1. Read custom prompt from `~/.claude/commands/compact.md`
2. Extract "Additional Instructions:" section from original prompt
3. Replace the prompt text with: custom prompt + "\n\n" + additional instructions
4. Return modified request body

#### 4. Endpoint Changes (`src/api/endpoints.py`)

Modify `create_message` endpoint to support passthru:

```python
@router.post("/v1/messages")
async def create_message(request: ClaudeMessagesRequest, http_request: Request, ...):
    if config.passthru_mode:
        return await handle_passthru_request(request, http_request)
    else:
        # existing OpenAI conversion flow
```

New passthru handler:
```python
async def handle_passthru_request(request: ClaudeMessagesRequest, http_request: Request):
    # Convert Pydantic model to dict
    request_body = request.model_dump(exclude_none=True)

    # Modify if compact request
    if is_compact_request(request_body.get("messages", [])):
        request_body = modify_compact_request(request_body)

    # Extract headers to forward
    headers = extract_anthropic_headers(http_request.headers)

    # Forward to Anthropic
    if request.stream:
        return StreamingResponse(...)
    else:
        response = await passthru_client.forward_request(request_body, headers)
        return JSONResponse(response)
```

### Data Flow

#### Non-Streaming Passthru

```
Claude Code CLI
    ↓ POST /v1/messages
Proxy (passthru mode)
    ↓ Detect compact request?
    ↓ Modify if yes
    ↓ POST https://api.anthropic.com/v1/messages
Anthropic API
    ↓ JSON response
Proxy
    ↓ Forward JSON response
Claude Code CLI
```

#### Streaming Passthru

```
Claude Code CLI
    ↓ POST /v1/messages (stream=true)
Proxy (passthru mode)
    ↓ Detect compact request?
    ↓ Modify if yes
    ↓ POST https://api.anthropic.com/v1/messages (stream=true)
Anthropic API
    ↓ SSE chunks
Proxy
    ↓ Forward SSE chunks
Claude Code CLI
```

### Compact Prompt Structure

Original compact prompt structure:
```
Your task is to create a detailed summary of the conversation so far, paying close attention to the user's explicit requests and your previous actions.
...
[main prompt body]
...
Additional Instructions:
[user-provided instructions from @~/.claude/compact-instructions.md]
```

Modified structure:
```
[Contents of ~/.claude/commands/compact.md]

Additional Instructions:
[user-provided instructions preserved from original]
```

## File Changes Summary

| File | Change Type | Description |
|------|------------|-------------|
| `src/core/config.py` | Modify | Add passthru_mode property, make OPENAI_API_KEY optional |
| `src/core/passthru_client.py` | New | HTTP client for Anthropic API forwarding |
| `src/conversion/compact_handler.py` | New | Compact request detection and modification |
| `src/api/endpoints.py` | Modify | Add passthru request handling |
| `src/main.py` | Modify | Update startup messages for passthru mode |

## Error Handling

1. **Custom compact file not found**: Fall through to original prompt (no modification)
2. **Custom compact file read error**: Log warning, use original prompt
3. **Anthropic API errors**: Forward error response as-is to client
4. **Network errors**: Return 502 Bad Gateway with descriptive message

## Testing Strategy

1. **Unit tests for compact detection**: Test various message formats
2. **Unit tests for prompt modification**: Test extraction and replacement
3. **Integration tests**: Test full passthru flow with mock Anthropic responses
4. **Manual testing**: Test with actual Claude Code CLI

## Configuration

| Variable | Description | Default |
|----------|-------------|---------|
| `OPENAI_API_KEY` | If unset, enables passthru mode | - |
| (no new vars) | Passthru uses forwarded auth | - |

## Security Considerations

1. **Auth forwarding**: Authorization header passed through as-is (no storage)
2. **No credential logging**: Never log auth headers
3. **HTTPS only**: All Anthropic API calls over HTTPS

## Out of Scope

1. Caching of responses
2. Rate limiting
3. Request logging/metrics
4. Multiple request modifiers (only compact for now)
