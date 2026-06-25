# Sample Custom Compact Prompt

This is a sample compact prompt that demonstrates how to customize Claude Code's conversation summaries.

Copy this file to `~/.claude/commands/compact.md` and modify it to suit your needs.

---

Your task is to create a detailed summary of the conversation so far.

# Instructions

1. Review all messages in the conversation history
2. Identify key topics, decisions, and action items
3. Preserve important technical details and context
4. Organize information in a clear, structured format

# Format

Use markdown formatting with clear sections:

## Overview
Brief summary of the conversation's main focus and objectives.

## Key Decisions
List important decisions that were made, with rationale where relevant.

## Technical Details
Preserve specific technical information such as:
- File paths and locations
- Code snippets or patterns discussed
- Configuration details
- API endpoints or integrations
- Dependencies or tools mentioned

## Action Items
Clear list of tasks to be completed, in priority order.

## Open Questions
Any unresolved questions or areas requiring further discussion.

## Context for Next Session
Important information to preserve for continuing this work later.

---

# Customization Tips

- Adjust sections to match your team's documentation standards
- Add domain-specific sections (e.g., "Security Considerations", "Performance Notes")
- Include templates for common patterns your team uses
- Specify formatting preferences (bullet points vs. numbered lists)
- Add reminders about what should always be included (e.g., "Always list modified files")

# Alternative Formats

## Minimal Format
For quick summaries, you could use:
- What was done
- What's next
- Blockers (if any)

## Engineering Format
For technical work:
- Problem statement
- Solution approach
- Implementation details
- Testing strategy
- Deployment notes

## Meeting Notes Format
For discussion summaries:
- Attendees/participants
- Topics discussed
- Decisions made
- Action items with owners
- Next meeting date
