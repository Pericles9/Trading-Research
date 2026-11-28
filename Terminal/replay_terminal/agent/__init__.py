"""The agent interface: lets an AI agent (Claude Code, or any MCP / HTTP / shell-capable agent) build indicators, composites, datasets, models and strategies on the Replay Terminal,
backtest them, test their robustness and chart them, with every piece checked for look-ahead before it is accepted.

One set of tools (tools.py, implemented by service.py, build.py and analysis.py) served three ways:
    MCP (stdio)   python -m Terminal.replay_terminal.agent mcp          registered for Claude Code in the repository's .mcp.json
    CLI (JSON)    python -m Terminal.replay_terminal.agent call TOOL '{...}'
    HTTP          POST http://127.0.0.1:8765/api/agent/call/TOOL        on the running terminal server

The guide for agents (and the humans configuring them) is Terminal/replay_terminal/AGENTS.md."""
