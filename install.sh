#!/bin/bash
# Claude Code Proxy Installation Script

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SHELL_INTEGRATION_FILE_ZSH="$SCRIPT_DIR/shell/claude-proxy.zsh"
SHELL_INTEGRATION_FILE_BASH="$SCRIPT_DIR/shell/claude-proxy.bash"

echo "Claude Code Proxy Installer"
echo "============================"
echo ""

# Detect shell
DETECTED_SHELL=""
RC_FILE=""

if [[ -n "$ZSH_VERSION" ]]; then
    DETECTED_SHELL="zsh"
    RC_FILE="$HOME/.zshrc"
    SHELL_INTEGRATION_FILE="$SHELL_INTEGRATION_FILE_ZSH"
elif [[ -n "$BASH_VERSION" ]]; then
    DETECTED_SHELL="bash"
    SHELL_INTEGRATION_FILE="$SHELL_INTEGRATION_FILE_BASH"
    if [[ -f "$HOME/.bash_profile" ]]; then
        RC_FILE="$HOME/.bash_profile"
    else
        RC_FILE="$HOME/.bashrc"
    fi
fi

if [[ -z "$DETECTED_SHELL" ]]; then
    echo "Could not detect your shell. Please manually add the appropriate source line:"
    echo "  For zsh: source $SHELL_INTEGRATION_FILE_ZSH"
    echo "  For bash: source $SHELL_INTEGRATION_FILE_BASH"
    exit 1
fi

echo "Detected shell: $DETECTED_SHELL"
echo "RC file: $RC_FILE"
echo ""

# Check if already installed
SOURCE_LINE="source $SHELL_INTEGRATION_FILE"
if grep -qF "$SOURCE_LINE" "$RC_FILE" 2>/dev/null; then
    echo "Claude proxy integration already installed in $RC_FILE"
else
    echo "Adding source line to $RC_FILE..."
    echo "" >> "$RC_FILE"
    echo "# Claude Code Proxy integration" >> "$RC_FILE"
    echo "$SOURCE_LINE" >> "$RC_FILE"
    echo "Added successfully!"
fi

echo ""

# Create ~/.claude/commands directory
CLAUDE_COMMANDS_DIR="$HOME/.claude/commands"
if [[ ! -d "$CLAUDE_COMMANDS_DIR" ]]; then
    echo "Creating $CLAUDE_COMMANDS_DIR..."
    mkdir -p "$CLAUDE_COMMANDS_DIR"
fi

# Copy sample compact.md if it doesn't exist
COMPACT_FILE="$CLAUDE_COMMANDS_DIR/compact.md"
if [[ ! -f "$COMPACT_FILE" ]]; then
    echo "Creating sample compact prompt at $COMPACT_FILE..."
    cat > "$COMPACT_FILE" << 'EOF'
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
EOF
    echo "Sample compact prompt created. Edit $COMPACT_FILE to customize."
else
    echo "Custom compact prompt already exists at $COMPACT_FILE"
fi

echo ""
echo "Installation complete!"
echo ""
echo "To start using the proxy, either:"
echo "  1. Restart your shell"
echo "  2. Run: source $RC_FILE"
echo ""
echo "The 'claude' command will now automatically route through the proxy."
echo ""
echo "Useful commands:"
echo "  claude-proxy-status  - Check if proxy is running"
echo "  claude-proxy-logs    - View proxy logs"
echo "  claude-proxy-stop    - Stop the proxy"
echo ""
