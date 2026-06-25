# Claude Code Proxy - Shell Integration (Bash)
# Source this file in your .bashrc: source /path/to/claude-code-proxy/shell/claude-proxy.bash

# Determine the directory containing this script
_CLAUDE_PROXY_DIR="${CLAUDE_PROXY_DIR:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)}"
_CLAUDE_PROXY_PORT="${CLAUDE_PROXY_PORT:-8082}"
_CLAUDE_PROXY_PID_FILE="/tmp/claude-proxy.pid"

_claude_proxy_running() {
    if [[ -f "$_CLAUDE_PROXY_PID_FILE" ]]; then
        local pid=$(cat "$_CLAUDE_PROXY_PID_FILE")
        if kill -0 "$pid" 2>/dev/null; then
            return 0
        fi
    fi
    if lsof -i ":$_CLAUDE_PROXY_PORT" >/dev/null 2>&1; then
        return 0
    fi
    return 1
}

_claude_proxy_start() {
    if _claude_proxy_running; then
        return 0
    fi

    # Rotate log if > 1MB
    local log_file="/tmp/claude-proxy.log"
    if [[ -f "$log_file" ]] && [[ $(stat -f%z "$log_file" 2>/dev/null || stat -c%s "$log_file" 2>/dev/null || echo 0) -gt 1048576 ]]; then
        rm -f "$log_file"
        echo "Rotated log file (exceeded 1MB)"
    fi

    echo "Starting Claude proxy in passthru mode..."
    (
        cd "$_CLAUDE_PROXY_DIR" && \
        unset OPENAI_API_KEY && \
        nohup uv run python src/main.py >> /tmp/claude-proxy.log 2>&1 &
        echo $! > "$_CLAUDE_PROXY_PID_FILE"
    )

    local retries=0
    while ! curl -s "http://localhost:$_CLAUDE_PROXY_PORT/health" >/dev/null 2>&1; do
        sleep 0.2
        retries=$((retries + 1))
        if [[ $retries -gt 25 ]]; then
            echo "Error: Proxy failed to start. Check /tmp/claude-proxy.log"
            return 1
        fi
    done
    echo "Proxy ready on port $_CLAUDE_PROXY_PORT"
}

_claude_proxy_stop() {
    if [[ -f "$_CLAUDE_PROXY_PID_FILE" ]]; then
        local pid=$(cat "$_CLAUDE_PROXY_PID_FILE")
        if kill -0 "$pid" 2>/dev/null; then
            echo "Stopping Claude proxy (PID $pid)..."
            kill "$pid" 2>/dev/null
            rm -f "$_CLAUDE_PROXY_PID_FILE"
        fi
    fi
    local port_pid=$(lsof -ti ":$_CLAUDE_PROXY_PORT" 2>/dev/null)
    if [[ -n "$port_pid" ]]; then
        kill "$port_pid" 2>/dev/null
    fi
}

# Wrapper function that auto-starts proxy and routes claude through it
claude() {
    if ! _claude_proxy_start; then
        echo "Falling back to direct Claude..."
        command claude "$@"
        return $?
    fi
    ANTHROPIC_BASE_URL="http://localhost:$_CLAUDE_PROXY_PORT" command claude "$@"
}

# Management aliases
alias claude-proxy-stop='_claude_proxy_stop'
alias claude-proxy-logs='tail -f /tmp/claude-proxy.log'
alias claude-proxy-status='_claude_proxy_running && echo "Proxy running" || echo "Proxy not running"'
