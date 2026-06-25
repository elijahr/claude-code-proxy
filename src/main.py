from fastapi import FastAPI
from src.api.endpoints import router as api_router
import uvicorn
import sys
import os
from src.core.config import config

app = FastAPI(title="Claude Code Proxy", version="1.0.0")

app.include_router(api_router)


def main():
    if len(sys.argv) > 1 and sys.argv[1] == "--help":
        print("Claude Code Proxy v1.0.0")
        print("")
        print("Usage: python src/main.py")
        print("")
        print("MODES:")
        print("  - PASSTHRU MODE: When OPENAI_API_KEY is NOT set")
        print("    Forwards requests to Anthropic API with optional request modification")
        print("    Custom compact prompt: ~/.claude/commands/compact.md")
        print("")
        print("  - CONVERSION MODE: When OPENAI_API_KEY IS set")
        print("    Converts Claude API requests to OpenAI format")
        print("")
        print("Environment variables:")
        print("  OPENAI_API_KEY - If set, enables conversion mode to OpenAI API")
        print("                   If not set, enables passthru mode to Anthropic API")
        print("  ANTHROPIC_API_KEY - Expected Anthropic API key for client validation")
        print("                      If set, clients must provide this exact API key")
        print(
            f"  OPENAI_BASE_URL - OpenAI API base URL (default: https://api.openai.com/v1)"
        )
        print(f"  BIG_MODEL - Model for opus requests (default: gpt-4o)")
        print(f"  MIDDLE_MODEL - Model for sonnet requests (default: gpt-4o)")
        print(f"  SMALL_MODEL - Model for haiku requests (default: gpt-4o-mini)")
        print(f"  HOST - Server host (default: 0.0.0.0)")
        print(f"  PORT - Server port (default: 8082)")
        print(f"  LOG_LEVEL - Logging level (default: INFO)")
        print(f"  REQUEST_TIMEOUT - Request timeout in seconds (default: 600)")
        print("")
        sys.exit(0)

    # Configuration summary based on mode
    print("Claude Code Proxy v1.0.0")
    print("Configuration loaded successfully")
    print("")

    if config.passthru_mode:
        print("MODE: PASSTHRU")
        print("  Target: https://api.anthropic.com/v1/messages")
        print("  Custom compact prompt: ~/.claude/commands/compact.md")
        compact_path = os.path.expanduser("~/.claude/commands/compact.md")
        if os.path.exists(compact_path):
            print("    (Custom prompt file found)")
        else:
            print("    (Custom prompt file not found - using default)")
    else:
        print("MODE: CONVERSION (Claude -> OpenAI)")
        print(f"  OpenAI Base URL: {config.openai_base_url}")
        print(f"  Big Model (opus): {config.big_model}")
        print(f"  Middle Model (sonnet): {config.middle_model}")
        print(f"  Small Model (haiku): {config.small_model}")
        print(f"  Max Tokens Limit: {config.max_tokens_limit}")

    print("")
    print(f"Request Timeout: {config.request_timeout}s")
    print(f"Server: {config.host}:{config.port}")
    if not config.passthru_mode:
        print(f"Client API Key Validation: {'Enabled' if config.anthropic_api_key else 'Disabled'}")
    print("")

    # Parse log level - extract just the first word to handle comments
    log_level = config.log_level.split()[0].lower()

    # Validate and set default if invalid
    valid_levels = ['debug', 'info', 'warning', 'error', 'critical']
    if log_level not in valid_levels:
        log_level = 'info'

    # Start server
    uvicorn.run(
        "src.main:app",
        host=config.host,
        port=config.port,
        log_level=log_level,
        reload=False,
    )


if __name__ == "__main__":
    main()
