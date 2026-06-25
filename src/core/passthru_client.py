"""
Anthropic API passthru client for forwarding requests.

This client forwards requests to the Anthropic API while preserving
authentication and relevant headers from the original request.
"""

import json
import httpx
from typing import Dict, Any, AsyncGenerator
from fastapi import HTTPException

from src.core.logging import logger


class AnthropicPassthruClient:
    """Async client for forwarding requests to Anthropic API."""

    ANTHROPIC_API_URL = "https://api.anthropic.com/v1/messages"

    # Headers to forward from the original request
    FORWARD_HEADERS = [
        "authorization",
        "anthropic-version",
        "anthropic-beta",
        "content-type",
        "x-api-key",
    ]

    def __init__(self, timeout: int = 600):
        """
        Initialize the passthru client.

        Args:
            timeout: Request timeout in seconds (default 600 for long Claude responses)
        """
        self.timeout = timeout

    def _get_forwarded_headers(self, original_headers: dict) -> dict:
        """
        Extract headers to forward to Anthropic API.

        Args:
            original_headers: Headers from the original request

        Returns:
            Dictionary of headers to forward
        """
        forward_headers = {}

        # Forward specified headers (case-insensitive lookup)
        for key in self.FORWARD_HEADERS:
            # Try exact match first
            if key in original_headers:
                forward_headers[key] = original_headers[key]
            # Try lowercase match
            elif key.lower() in original_headers:
                forward_headers[key] = original_headers[key.lower()]

        # Ensure content-type is set
        if "content-type" not in forward_headers:
            forward_headers["content-type"] = "application/json"

        return forward_headers

    async def forward_request(
        self,
        request_body: dict,
        headers: dict,
    ) -> dict:
        """
        Forward non-streaming request to Anthropic API.

        Args:
            request_body: The request body to forward
            headers: Headers from the original request

        Returns:
            The JSON response from Anthropic API

        Raises:
            HTTPException: On API errors or network issues
        """
        forward_headers = self._get_forwarded_headers(headers)

        logger.debug(f"Forwarding request to {self.ANTHROPIC_API_URL}")

        async with httpx.AsyncClient(timeout=self.timeout) as client:
            try:
                response = await client.post(
                    self.ANTHROPIC_API_URL,
                    json=request_body,
                    headers=forward_headers,
                )

                if response.status_code >= 400:
                    try:
                        error_body = response.json() if response.content else {"error": "Unknown error"}
                    except json.JSONDecodeError:
                        error_body = {"error": response.text or "Unknown error"}

                    logger.error(f"Anthropic API error: {response.status_code} - {error_body}")
                    raise HTTPException(
                        status_code=response.status_code,
                        detail=error_body
                    )

                return response.json()

            except httpx.TimeoutException:
                logger.error("Request to Anthropic API timed out")
                raise HTTPException(
                    status_code=504,
                    detail="Request to Anthropic API timed out"
                )
            except httpx.RequestError as e:
                logger.error(f"Failed to connect to Anthropic API: {e}")
                raise HTTPException(
                    status_code=502,
                    detail=f"Failed to connect to Anthropic API: {str(e)}"
                )

    async def forward_request_stream(
        self,
        request_body: dict,
        headers: dict,
    ) -> AsyncGenerator[str, None]:
        """
        Forward streaming request to Anthropic API.

        Args:
            request_body: The request body to forward
            headers: Headers from the original request

        Yields:
            SSE event lines from the Anthropic API

        Raises:
            HTTPException: On API errors or network issues
        """
        forward_headers = self._get_forwarded_headers(headers)

        logger.debug(f"Forwarding streaming request to {self.ANTHROPIC_API_URL}")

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
                        except json.JSONDecodeError:
                            error_body = {"error": error_content.decode() if error_content else "Unknown error"}

                        logger.error(f"Anthropic API error: {response.status_code} - {error_body}")
                        raise HTTPException(
                            status_code=response.status_code,
                            detail=error_body
                        )

                    # Stream SSE events
                    async for line in response.aiter_lines():
                        if line:
                            yield line + "\n"

            except httpx.TimeoutException:
                logger.error("Streaming request to Anthropic API timed out")
                raise HTTPException(
                    status_code=504,
                    detail="Request to Anthropic API timed out"
                )
            except httpx.RequestError as e:
                logger.error(f"Failed to connect to Anthropic API: {e}")
                raise HTTPException(
                    status_code=502,
                    detail=f"Failed to connect to Anthropic API: {str(e)}"
                )
