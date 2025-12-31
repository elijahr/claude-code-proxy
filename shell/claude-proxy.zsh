# Claude Code Proxy - Shell Integration
# Source this file in your .zshrc: source /path/to/claude-code-proxy/shell/claude-proxy.zsh

# Determine the directory containing this script
_CLAUDE_PROXY_DIR="${CLAUDE_PROXY_DIR:-$(dirname "${(%):-%x}")/..}"
_CLAUDE_PROXY_PID_FILE="/tmp/claude-proxy.pid"
_CLAUDE_PROXY_PORT_FILE="/tmp/claude-proxy.port"

_claude_proxy_find_free_port() {
    # Find a random unused port in the ephemeral range (49152-65535)
    local port
    while true; do
        port=$((RANDOM % 16383 + 49152))
        if ! lsof -i ":$port" >/dev/null 2>&1; then
            echo "$port"
            return 0
        fi
    done
}

_claude_proxy_get_port() {
    if [[ -f "$_CLAUDE_PROXY_PORT_FILE" ]]; then
        cat "$_CLAUDE_PROXY_PORT_FILE"
    else
        echo ""
    fi
}

_claude_proxy_running() {
    if [[ -f "$_CLAUDE_PROXY_PID_FILE" ]]; then
        local pid=$(cat "$_CLAUDE_PROXY_PID_FILE")
        if kill -0 "$pid" 2>/dev/null; then
            return 0
        fi
    fi
    local port=$(_claude_proxy_get_port)
    if [[ -n "$port" ]] && lsof -i ":$port" >/dev/null 2>&1; then
        return 0
    fi
    return 1
}

_claude_proxy_start() {
    if _claude_proxy_running; then
        return 0
    fi

    # Find an unused port
    local port=$(_claude_proxy_find_free_port)
    echo "$port" > "$_CLAUDE_PROXY_PORT_FILE"

    # Rotate log if > 1MB
    local log_file="/tmp/claude-proxy.log"
    if [[ -f "$log_file" ]] && [[ $(stat -f%z "$log_file" 2>/dev/null || echo 0) -gt 1048576 ]]; then
        rm -f "$log_file"
        echo "Rotated log file (exceeded 1MB)"
    fi

    echo "Starting Claude proxy in passthru mode..."
    (
        cd "$_CLAUDE_PROXY_DIR" && \
        unset OPENAI_API_KEY && \
        PORT="$port" nohup uv run python src/main.py >> /tmp/claude-proxy.log 2>&1 &
        echo $! > "$_CLAUDE_PROXY_PID_FILE"
    )

    local retries=0
    while ! curl -s "http://localhost:$port/health" >/dev/null 2>&1; do
        sleep 0.2
        retries=$((retries + 1))
        if [[ $retries -gt 25 ]]; then
            echo "Error: Proxy failed to start. Check /tmp/claude-proxy.log"
            rm -f "$_CLAUDE_PROXY_PORT_FILE"
            return 1
        fi
    done
    echo "Proxy ready on port $port"
}

_claude_proxy_stop() {
    if [[ -f "$_CLAUDE_PROXY_PID_FILE" ]]; then
        local pid=$(cat "$_CLAUDE_PROXY_PID_FILE")
        if kill -0 "$pid" 2>/dev/null; then
            echo "Stopping Claude proxy (PID $pid)..."
            kill "$pid" 2>/dev/null
        fi
        rm -f "$_CLAUDE_PROXY_PID_FILE"
    fi
    local port=$(_claude_proxy_get_port)
    if [[ -n "$port" ]]; then
        local port_pid=$(lsof -ti ":$port" 2>/dev/null)
        if [[ -n "$port_pid" ]]; then
            kill "$port_pid" 2>/dev/null
        fi
    fi
    rm -f "$_CLAUDE_PROXY_PORT_FILE"
}

# Wrapper function that auto-starts proxy and routes claude through it
claude() {
    if ! _claude_proxy_start; then
        echo "Falling back to direct Claude..."
        command claude "$@"
        return $?
    fi
    local port=$(_claude_proxy_get_port)
    ANTHROPIC_BASE_URL="http://localhost:$port" command claude "$@"
}

# Management aliases
alias claude-proxy-stop='_claude_proxy_stop'
alias claude-proxy-logs='tail -f /tmp/claude-proxy.log'
alias claude-proxy-status='_claude_proxy_running && echo "Proxy running on port $(_claude_proxy_get_port)" || echo "Proxy not running"'
