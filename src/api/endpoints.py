from fastapi import APIRouter, HTTPException, Request, Header, Depends
from fastapi.responses import JSONResponse, StreamingResponse
from datetime import datetime
import json
import uuid
from typing import Optional, Union

from src.core.config import config
from src.core.logging import logger
from src.models.claude import ClaudeMessagesRequest, ClaudeTokenCountRequest

# Model cache for tracking Claude model versions
from src.core.model_cache import model_cache

# Conditional imports based on mode
if config.passthru_mode:
    from src.core.passthru_client import AnthropicPassthruClient
    from src.conversion.compact_handler import is_compact_request, modify_compact_request
else:
    from src.core.client import OpenAIClient
    from src.conversion.request_converter import convert_claude_to_openai
    from src.conversion.response_converter import (
        convert_openai_to_claude_response,
        convert_openai_streaming_to_claude_with_cancellation,
    )
    from src.core.model_manager import model_manager

router = APIRouter()

# Initialize the appropriate client based on mode
if config.passthru_mode:
    passthru_client = AnthropicPassthruClient(timeout=config.request_timeout)
    openai_client = None
else:
    # Get custom headers from config
    custom_headers = config.get_custom_headers()
    openai_client = OpenAIClient(
        config.openai_api_key,
        config.openai_base_url,
        config.request_timeout,
        api_version=config.azure_api_version,
        custom_headers=custom_headers,
    )
    passthru_client = None


def extract_anthropic_headers(headers) -> dict:
    """Extract relevant headers for Anthropic API forwarding."""
    result = {}
    header_keys = ["authorization", "anthropic-version", "anthropic-beta", "content-type", "x-api-key"]
    for key in header_keys:
        value = headers.get(key)
        if value:
            result[key] = value
    return result


async def handle_passthru_request(
    http_request: Request,
) -> Union[JSONResponse, StreamingResponse]:
    """Handle request in passthru mode - forwards raw request body."""
    # Read raw request body to preserve all fields (avoid Pydantic stripping unknown fields)
    raw_body = await http_request.body()
    try:
        request_body = json.loads(raw_body)
    except json.JSONDecodeError as e:
        raise HTTPException(status_code=400, detail=f"Invalid JSON: {str(e)}")

    # Track model version
    model_name = request_body.get("model", "")
    if model_name:
        model_cache.track_model(model_name)

    # Check for compact request and modify if needed
    if is_compact_request(request_body.get("messages", [])):
        logger.info("Detected compact request, checking for custom prompt")
        request_body = modify_compact_request(request_body)

    # Extract headers to forward
    headers = extract_anthropic_headers(http_request.headers)

    is_streaming = request_body.get("stream", False)
    logger.debug(f"Passthru request: model={model_name}, stream={is_streaming}")

    if is_streaming:
        # Streaming response
        return StreamingResponse(
            passthru_client.forward_request_stream(request_body, headers),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
                "Access-Control-Allow-Origin": "*",
                "Access-Control-Allow-Headers": "*",
            },
        )
    else:
        # Non-streaming response
        response = await passthru_client.forward_request(request_body, headers)
        return JSONResponse(content=response)


async def validate_api_key(x_api_key: Optional[str] = Header(None), authorization: Optional[str] = Header(None)):
    """Validate the client's API key from either x-api-key header or Authorization header."""
    # In passthru mode, we don't validate - the real Anthropic API will validate
    if config.passthru_mode:
        return

    client_api_key = None

    # Extract API key from headers
    if x_api_key:
        client_api_key = x_api_key
    elif authorization and authorization.startswith("Bearer "):
        client_api_key = authorization.replace("Bearer ", "")

    # Skip validation if ANTHROPIC_API_KEY is not set in the environment
    if not config.anthropic_api_key:
        return

    # Validate the client API key
    if not client_api_key or not config.validate_client_api_key(client_api_key):
        logger.warning("Invalid API key provided by client")
        raise HTTPException(
            status_code=401,
            detail="Invalid API key. Please provide a valid Anthropic API key."
        )


@router.post("/v1/messages")
async def create_message(http_request: Request, _: None = Depends(validate_api_key)):
    try:
        # Passthru mode: bypass Pydantic validation, forward raw request
        if config.passthru_mode:
            return await handle_passthru_request(http_request)

        # Conversion mode: parse and validate with Pydantic
        raw_body = await http_request.body()
        try:
            body_json = json.loads(raw_body)
        except json.JSONDecodeError as e:
            raise HTTPException(status_code=400, detail=f"Invalid JSON: {str(e)}")

        request = ClaudeMessagesRequest(**body_json)

        # Track model version for dynamic model cache
        model_cache.track_model(request.model)

        # Original OpenAI conversion flow
        logger.debug(
            f"Processing Claude request: model={request.model}, stream={request.stream}"
        )

        # Generate unique request ID for cancellation tracking
        request_id = str(uuid.uuid4())

        # Convert Claude request to OpenAI format
        openai_request = convert_claude_to_openai(request, model_manager)

        # Check if client disconnected before processing
        if await http_request.is_disconnected():
            raise HTTPException(status_code=499, detail="Client disconnected")

        if request.stream:
            # Streaming response - wrap in error handling
            try:
                openai_stream = openai_client.create_chat_completion_stream(
                    openai_request, request_id
                )
                return StreamingResponse(
                    convert_openai_streaming_to_claude_with_cancellation(
                        openai_stream,
                        request,
                        logger,
                        http_request,
                        openai_client,
                        request_id,
                    ),
                    media_type="text/event-stream",
                    headers={
                        "Cache-Control": "no-cache",
                        "Connection": "keep-alive",
                        "Access-Control-Allow-Origin": "*",
                        "Access-Control-Allow-Headers": "*",
                    },
                )
            except HTTPException as e:
                # Convert to proper error response for streaming
                logger.error(f"Streaming error: {e.detail}")
                import traceback

                logger.error(traceback.format_exc())
                error_message = openai_client.classify_openai_error(e.detail)
                error_response = {
                    "type": "error",
                    "error": {"type": "api_error", "message": error_message},
                }
                return JSONResponse(status_code=e.status_code, content=error_response)
        else:
            # Non-streaming response
            openai_response = await openai_client.create_chat_completion(
                openai_request, request_id
            )
            claude_response = convert_openai_to_claude_response(
                openai_response, request
            )
            return claude_response
    except HTTPException:
        raise
    except Exception as e:
        import traceback

        logger.error(f"Unexpected error processing request: {e}")
        logger.error(traceback.format_exc())
        if openai_client:
            error_message = openai_client.classify_openai_error(str(e))
        else:
            error_message = str(e)
        raise HTTPException(status_code=500, detail=error_message)


@router.post("/v1/messages/count_tokens")
async def count_tokens(request: ClaudeTokenCountRequest, _: None = Depends(validate_api_key)):
    try:
        # For token counting, we'll use a simple estimation
        # In a real implementation, you might want to use tiktoken or similar

        total_chars = 0

        # Count system message characters
        if request.system:
            if isinstance(request.system, str):
                total_chars += len(request.system)
            elif isinstance(request.system, list):
                for block in request.system:
                    if hasattr(block, "text"):
                        total_chars += len(block.text)

        # Count message characters
        for msg in request.messages:
            if msg.content is None:
                continue
            elif isinstance(msg.content, str):
                total_chars += len(msg.content)
            elif isinstance(msg.content, list):
                for block in msg.content:
                    if hasattr(block, "text") and block.text is not None:
                        total_chars += len(block.text)

        # Rough estimation: 4 characters per token
        estimated_tokens = max(1, total_chars // 4)

        return {"input_tokens": estimated_tokens}

    except Exception as e:
        logger.error(f"Error counting tokens: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/health")
async def health_check():
    """Health check endpoint"""
    if config.passthru_mode:
        return {
            "status": "healthy",
            "mode": "passthru",
            "timestamp": datetime.now().isoformat(),
            "target": "https://api.anthropic.com/v1/messages",
        }
    else:
        return {
            "status": "healthy",
            "mode": "conversion",
            "timestamp": datetime.now().isoformat(),
            "openai_api_configured": bool(config.openai_api_key),
            "api_key_valid": config.validate_api_key(),
            "client_api_key_validation": bool(config.anthropic_api_key),
        }


@router.get("/test-connection")
async def test_connection():
    """Test API connectivity"""
    if config.passthru_mode:
        return {
            "status": "info",
            "message": "Running in passthru mode - requests are forwarded to Anthropic API",
            "mode": "passthru",
            "target": "https://api.anthropic.com/v1/messages",
            "timestamp": datetime.now().isoformat(),
        }

    try:
        # Simple test request to verify API connectivity
        test_response = await openai_client.create_chat_completion(
            {
                "model": config.small_model,
                "messages": [{"role": "user", "content": "Hello"}],
                "max_tokens": 5,
            }
        )

        return {
            "status": "success",
            "message": "Successfully connected to OpenAI API",
            "model_used": config.small_model,
            "timestamp": datetime.now().isoformat(),
            "response_id": test_response.get("id", "unknown"),
        }

    except Exception as e:
        logger.error(f"API connectivity test failed: {e}")
        return JSONResponse(
            status_code=503,
            content={
                "status": "failed",
                "error_type": "API Error",
                "message": str(e),
                "timestamp": datetime.now().isoformat(),
                "suggestions": [
                    "Check your OPENAI_API_KEY is valid",
                    "Verify your API key has the necessary permissions",
                    "Check if you have reached rate limits",
                ],
            },
        )


@router.get("/")
async def root():
    """Root endpoint"""
    if config.passthru_mode:
        return {
            "message": "Claude Code Proxy v1.0.0 - Passthru Mode",
            "status": "running",
            "mode": "passthru",
            "config": {
                "target": "https://api.anthropic.com/v1/messages",
                "custom_compact_prompt": "~/.claude/commands/compact.md",
            },
            "endpoints": {
                "messages": "/v1/messages",
                "count_tokens": "/v1/messages/count_tokens",
                "health": "/health",
                "test_connection": "/test-connection",
            },
        }
    else:
        return {
            "message": "Claude-to-OpenAI API Proxy v1.0.0",
            "status": "running",
            "mode": "conversion",
            "config": {
                "openai_base_url": config.openai_base_url,
                "max_tokens_limit": config.max_tokens_limit,
                "api_key_configured": bool(config.openai_api_key),
                "client_api_key_validation": bool(config.anthropic_api_key),
                "big_model": config.big_model,
                "small_model": config.small_model,
            },
            "endpoints": {
                "messages": "/v1/messages",
                "count_tokens": "/v1/messages/count_tokens",
                "health": "/health",
                "test_connection": "/test-connection",
            },
        }
