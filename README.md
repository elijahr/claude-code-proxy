# Claude Code Proxy

A proxy server that enables **Claude Code** to work with OpenAI-compatible API providers OR enhances the Claude Code experience with custom prompts and automatic model upgrades. The proxy operates in two modes:

1. **Passthru Mode**: Forwards requests to Anthropic API with optional custom compact prompts and model upgrades
2. **Conversion Mode**: Converts Claude API requests to OpenAI-compatible format for alternative providers

![Claude Code Proxy](demo.png)

## Features

### Core Features (Both Modes)
- **Full Claude API Compatibility**: Complete `/v1/messages` endpoint support
- **Streaming Responses**: Real-time SSE streaming support
- **Error Handling**: Comprehensive error handling and logging

### Passthru Mode Features
- **Custom Compact Prompts**: Override Claude Code's default compact/summary prompt with your own
- **Automatic Model Upgrades**: Compact requests automatically upgrade to Opus for better quality
- **Dynamic Model Cache**: Tracks and remembers the latest Claude model versions
- **Zero Configuration**: Works out of the box with your existing Anthropic API key

### Conversion Mode Features
- **Multiple Provider Support**: OpenAI, Azure OpenAI, local models (Ollama), and any OpenAI-compatible API
- **Smart Model Mapping**: Configure BIG and SMALL models via environment variables
- **Function Calling**: Complete tool use support with proper conversion
- **Image Support**: Base64 encoded image input
- **Custom Headers**: Automatic injection of custom HTTP headers for API requests

## Quick Start

### Passthru Mode (Recommended for Claude Code Enhancement)

Passthru mode enhances Claude Code with custom compact prompts and automatic model upgrades while using your existing Anthropic API key.

#### Automatic Shell Integration

```bash
# Clone the repository
git clone https://github.com/yourusername/claude-code-proxy.git
cd claude-code-proxy

# Install dependencies
uv sync

# Run the installer
./install.sh
```

The installer will:
- Detect your shell (zsh or bash) and add the appropriate integration
- Add the proxy integration to your shell rc file (.zshrc, .bashrc, or .bash_profile)
- Create `~/.claude/commands/` directory
- Generate a sample `compact.md` prompt

After installation, restart your shell or run `source ~/.zshrc` (or `source ~/.bashrc`).

The `claude` command will now automatically start the proxy and route requests through it.

#### Manual Setup (Alternative)

If you prefer manual setup:

```bash
# Install dependencies
uv sync

# Source the shell integration in your .zshrc or .bashrc
# For zsh:
echo 'source /path/to/claude-code-proxy/shell/claude-proxy.zsh' >> ~/.zshrc
# For bash:
echo 'source /path/to/claude-code-proxy/shell/claude-proxy.bash' >> ~/.bashrc

# Create the commands directory
mkdir -p ~/.claude/commands

# Restart your shell
exec zsh
```

### Conversion Mode (For Alternative LLM Providers)

Use this mode to route Claude Code requests to OpenAI-compatible providers.

#### 1. Install Dependencies

```bash
# Using UV (recommended)
uv sync

# Or using pip
pip install -r requirements.txt
```

#### 2. Configure

```bash
cp .env.example .env
# Edit .env and add your OPENAI_API_KEY and other settings
```

#### 3. Start Server

```bash
# Direct run
python start_proxy.py

# Or with UV
uv run claude-code-proxy

# Or with docker compose
docker compose up -d
```

#### 4. Use with Claude Code

```bash
# If ANTHROPIC_API_KEY is not set in the proxy:
ANTHROPIC_BASE_URL=http://localhost:8082 ANTHROPIC_API_KEY="any-value" claude

# If ANTHROPIC_API_KEY is set in the proxy:
ANTHROPIC_BASE_URL=http://localhost:8082 ANTHROPIC_API_KEY="exact-matching-key" claude
```

## Configuration

The application automatically loads environment variables from a `.env` file in the project root using `python-dotenv`. You can also set environment variables directly in your shell.

### Operating Modes

The proxy automatically selects its mode based on environment variables:

- **Passthru Mode**: Active when `OPENAI_API_KEY` is **NOT** set
  - Forwards requests to `https://api.anthropic.com/v1/messages`
  - Detects compact requests and optionally replaces the prompt
  - Automatically upgrades compact requests to use the latest Opus model
  - Uses your Anthropic API key from Claude Code

- **Conversion Mode**: Active when `OPENAI_API_KEY` **IS** set
  - Converts Claude API requests to OpenAI-compatible format
  - Routes to configured `OPENAI_BASE_URL`
  - Maps Claude models to your configured models

### Passthru Mode Configuration

Passthru mode requires minimal configuration and works with Claude Code's existing authentication.

#### Custom Compact Prompt

Create or edit `~/.claude/commands/compact.md` to customize the compact/summary prompt.

A sample prompt is available at `examples/compact-prompt-sample.md` in this repository.

Basic example:

```markdown
Your task is to create a detailed summary of the conversation so far.

# Instructions

1. Review all messages in the conversation history
2. Identify key topics, decisions, and action items
3. Preserve important technical details and context
4. Organize information in a clear, structured format

# Format

Use markdown formatting with clear sections:
- Overview
- Key Decisions
- Technical Details
- Action Items
- Open Questions

Keep the summary comprehensive but concise.
```

See `examples/compact-prompt-sample.md` for more detailed examples and customization tips.

When Claude Code issues a compact request:
1. The proxy detects it by checking for the compact prompt signature
2. If `~/.claude/commands/compact.md` exists, replaces the prompt with its contents
3. Preserves any "Additional Instructions:" from the original compact request
4. Automatically upgrades the model to the latest Opus version

#### Model Cache

The proxy tracks Claude model versions in `~/.claude/model-cache.json`:

```json
{
  "opus": "claude-opus-4-5-20251101",
  "sonnet": "claude-3-5-sonnet-20241022",
  "haiku": "claude-3-5-haiku-20241022"
}
```

This cache is automatically updated as you use different Claude models, ensuring compact requests always use the latest Opus model you've accessed.

#### Shell Integration Commands

After installing the shell integration, these commands are available:

```bash
# Check proxy status (shows port if running)
claude-proxy-status

# View proxy logs
claude-proxy-logs

# Stop the proxy
claude-proxy-stop

# The proxy is auto-started when you run:
claude
```

The proxy runs in the background and automatically starts when you use the `claude` command. Each time it starts, it selects a random unused port to avoid conflicts.

### Conversion Mode Environment Variables

**Mode Selection:**

- `OPENAI_API_KEY` - When set, enables conversion mode. When unset, enables passthru mode.

**Required (Conversion Mode Only):**

- `OPENAI_API_KEY` - Your API key for the target provider

**Security (Conversion Mode Only):**

- `ANTHROPIC_API_KEY` - Expected Anthropic API key for client validation
  - If set, clients must provide this exact API key to access the proxy
  - If not set, any API key will be accepted
  - Not used in passthru mode (Anthropic validates directly)

**Model Configuration (Conversion Mode Only):**

- `BIG_MODEL` - Model for Claude opus requests (default: `gpt-4o`)
- `MIDDLE_MODEL` - Model for Claude sonnet requests (default: `gpt-4o`)
- `SMALL_MODEL` - Model for Claude haiku requests (default: `gpt-4o-mini`)

**API Configuration (Conversion Mode Only):**

- `OPENAI_BASE_URL` - API base URL (default: `https://api.openai.com/v1`)

**Server Settings (Both Modes):**

- `HOST` - Server host (default: `0.0.0.0`)
- `PORT` - Server port (default: `8082`)
- `LOG_LEVEL` - Logging level (default: `WARNING`)

**Performance (Both Modes):**

- `MAX_TOKENS_LIMIT` - Token limit, conversion mode only (default: `4096`)
- `REQUEST_TIMEOUT` - Request timeout in seconds (default: `600`)

**Custom Headers:**

- `CUSTOM_HEADER_*` - Custom headers for API requests (e.g., `CUSTOM_HEADER_ACCEPT`, `CUSTOM_HEADER_AUTHORIZATION`)
  - Uncomment in `.env` file to enable custom headers

### Custom Headers Configuration

Add custom headers to your API requests by setting environment variables with the `CUSTOM_HEADER_` prefix:

```bash
# Uncomment to enable custom headers
# CUSTOM_HEADER_ACCEPT="application/jsonstream"
# CUSTOM_HEADER_CONTENT_TYPE="application/json"
# CUSTOM_HEADER_USER_AGENT="your-app/1.0.0"
# CUSTOM_HEADER_AUTHORIZATION="Bearer your-token"
# CUSTOM_HEADER_X_API_KEY="your-api-key"
# CUSTOM_HEADER_X_CLIENT_ID="your-client-id"
# CUSTOM_HEADER_X_CLIENT_VERSION="1.0.0"
# CUSTOM_HEADER_X_REQUEST_ID="unique-request-id"
# CUSTOM_HEADER_X_TRACE_ID="trace-123"
# CUSTOM_HEADER_X_SESSION_ID="session-456"
```

### Header Conversion Rules

Environment variables with the `CUSTOM_HEADER_` prefix are automatically converted to HTTP headers:

- Environment variable: `CUSTOM_HEADER_ACCEPT`
- HTTP Header: `ACCEPT`

- Environment variable: `CUSTOM_HEADER_X_API_KEY`
- HTTP Header: `X-API-KEY`

- Environment variable: `CUSTOM_HEADER_AUTHORIZATION`
- HTTP Header: `AUTHORIZATION`

### Supported Header Types

- **Content Type**: `ACCEPT`, `CONTENT-TYPE`
- **Authentication**: `AUTHORIZATION`, `X-API-KEY`
- **Client Identification**: `USER-AGENT`, `X-CLIENT-ID`, `X-CLIENT-VERSION`
- **Tracking**: `X-REQUEST-ID`, `X-TRACE-ID`, `X-SESSION-ID`

### Usage Example

```bash
# Basic configuration
OPENAI_API_KEY="sk-your-openai-api-key-here"
OPENAI_BASE_URL="https://api.openai.com/v1"

# Enable custom headers (uncomment as needed)
CUSTOM_HEADER_ACCEPT="application/jsonstream"
CUSTOM_HEADER_CONTENT_TYPE="application/json"
CUSTOM_HEADER_USER_AGENT="my-app/1.0.0"
CUSTOM_HEADER_AUTHORIZATION="Bearer my-token"
```

The proxy will automatically include these headers in all API requests to the target LLM provider.

### Model Mapping

The proxy maps Claude model requests to your configured models:

| Claude Request                 | Mapped To     | Environment Variable   |
| ------------------------------ | ------------- | ---------------------- |
| Models with "haiku"            | `SMALL_MODEL` | Default: `gpt-4o-mini` |
| Models with "sonnet"           | `MIDDLE_MODEL`| Default: `BIG_MODEL`   |
| Models with "opus"             | `BIG_MODEL`   | Default: `gpt-4o`      |

### Provider Examples

#### OpenAI

```bash
OPENAI_API_KEY="sk-your-openai-key"
OPENAI_BASE_URL="https://api.openai.com/v1"
BIG_MODEL="gpt-4o"
MIDDLE_MODEL="gpt-4o"
SMALL_MODEL="gpt-4o-mini"
```

#### Azure OpenAI

```bash
OPENAI_API_KEY="your-azure-key"
OPENAI_BASE_URL="https://your-resource.openai.azure.com/openai/deployments/your-deployment"
BIG_MODEL="gpt-4"
MIDDLE_MODEL="gpt-4"
SMALL_MODEL="gpt-35-turbo"
```

#### Local Models (Ollama)

```bash
OPENAI_API_KEY="dummy-key"  # Required but can be dummy
OPENAI_BASE_URL="http://localhost:11434/v1"
BIG_MODEL="llama3.1:70b"
MIDDLE_MODEL="llama3.1:70b"
SMALL_MODEL="llama3.1:8b"
```

#### Other Providers

Any OpenAI-compatible API can be used by setting the appropriate `OPENAI_BASE_URL`.

## Usage Examples

### Basic Chat

```python
import httpx

response = httpx.post(
    "http://localhost:8082/v1/messages",
    json={
        "model": "claude-3-5-sonnet-20241022",  # Maps to MIDDLE_MODEL
        "max_tokens": 100,
        "messages": [
            {"role": "user", "content": "Hello!"}
        ]
    }
)
```

## Use Cases

### Passthru Mode Use Cases

1. **Custom Compact Prompts**: Replace Claude Code's default summary prompt with your own format
   - Tailored to your team's documentation standards
   - Include specific sections or information you need preserved
   - Maintain consistency across projects

2. **Automatic Model Upgrades**: Ensure compact requests use the most powerful model
   - Compact requests automatically use the latest Opus model
   - Better quality summaries without manual model selection
   - Tracks model versions dynamically

3. **Transparent Integration**: No changes to your workflow
   - Works with your existing Anthropic API key
   - Auto-starts when you run `claude`
   - No manual proxy management needed

### Conversion Mode Use Cases

1. **Use Alternative Providers**: Route Claude Code to OpenAI, Azure, or local models
2. **Cost Optimization**: Use different model tiers for different tasks
3. **Local Development**: Work with local models like Ollama
4. **Custom Headers**: Add required headers for enterprise APIs

## Integration with Claude Code

### Passthru Mode (Automatic)

After installing the shell integration, the proxy automatically starts when you use Claude Code:

```bash
# Just use claude normally - the proxy auto-starts
claude

# The wrapper function handles:
# 1. Starting the proxy if not running
# 2. Setting ANTHROPIC_BASE_URL
# 3. Routing your request through the proxy
```

### Conversion Mode (Manual)

For conversion mode, manually configure the proxy:

```bash
# Start the proxy
python start_proxy.py

# Use Claude Code with the proxy
ANTHROPIC_BASE_URL=http://localhost:8082 claude

# Or set permanently
export ANTHROPIC_BASE_URL=http://localhost:8082
claude
```

## Testing

Test proxy functionality:

```bash
# Run comprehensive tests
python src/test_claude_to_openai.py
```

## Development

### Using UV

```bash
# Install dependencies
uv sync

# Run server
uv run claude-code-proxy

# Format code
uv run black src/
uv run isort src/

# Type checking
uv run mypy src/
```

### Project Structure

```
claude-code-proxy/
├── src/
│   ├── main.py                     # Main server
│   ├── api/
│   │   └── endpoints.py            # API endpoints
│   ├── core/
│   │   ├── config.py               # Configuration
│   │   ├── passthru_client.py      # Passthru mode client
│   │   ├── model_cache.py          # Dynamic model tracking
│   │   └── client.py               # OpenAI client (conversion mode)
│   ├── conversion/
│   │   ├── compact_handler.py      # Compact request detection & modification
│   │   ├── request_converter.py    # Claude -> OpenAI conversion
│   │   └── response_converter.py   # OpenAI -> Claude conversion
│   └── models/
│       ├── claude.py               # Claude API models
│       └── openai.py               # OpenAI API models
├── shell/
│   ├── claude-proxy.zsh            # Shell integration (zsh)
│   └── claude-proxy.bash           # Shell integration (bash)
├── examples/
│   └── compact-prompt-sample.md    # Sample custom compact prompt
├── install.sh                      # Installation script
├── start_proxy.py                  # Startup script
├── .env.example                    # Config template
└── README.md                       # This file
```

## Performance

- **Async/await** for high concurrency
- **Connection pooling** for efficiency
- **Streaming support** for real-time responses
- **Configurable timeouts** and retries
- **Smart error handling** with detailed logging

## Troubleshooting

### Passthru Mode

**Proxy won't start**
```bash
# Check the logs
claude-proxy-logs

# Common issues:
# - UV not installed: Run `pip install uv`
# - Dependencies missing: Run `uv sync` in the repo directory
```

**Custom compact prompt not working**
```bash
# Verify the file exists and has content
cat ~/.claude/commands/compact.md

# Check proxy logs to see if it's being loaded
claude-proxy-logs
```

**Model not upgrading for compact requests**
```bash
# Check the model cache
cat ~/.claude/model-cache.json

# The cache builds as you use different models
# Use an opus model once to populate the cache
```

**Proxy starts but requests fail**
```bash
# Ensure you're using your real Anthropic API key
# The proxy forwards to api.anthropic.com

# Check if OPENAI_API_KEY is set (it should NOT be for passthru mode)
env | grep OPENAI_API_KEY

# If set, unset it:
unset OPENAI_API_KEY
claude-proxy-stop  # Restart the proxy
```

### Conversion Mode

**Connection errors**
- Verify `OPENAI_API_KEY` is set correctly
- Check `OPENAI_BASE_URL` matches your provider
- Ensure network connectivity to the API endpoint

**Model mapping issues**
- Check `BIG_MODEL`, `MIDDLE_MODEL`, and `SMALL_MODEL` settings
- Verify the models exist in your provider
- Review logs for detailed error messages

### General

**High latency**
- Check `REQUEST_TIMEOUT` setting
- Monitor `claude-proxy-logs` for slow requests
- Verify network connectivity

**Port conflicts (Conversion Mode)**
```bash
# Find what's using the configured port
lsof -i :8082

# Use a different port via environment variable
PORT=8083 python start_proxy.py
```

Note: Passthru mode (shell integration) automatically selects an unused port each time it starts, so port conflicts are not an issue.

## License

MIT License
