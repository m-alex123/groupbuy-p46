# CLAUDE.md

This repository uses [AGENTS.md](AGENTS.md) as the single source of truth for agent instructions, architecture rules, and verification gates.

Read [AGENTS.md](AGENTS.md) and [CONTEXT.md](CONTEXT.md) before making changes.

## Quick Verification Commands
- Lint agent ledgers: `python3 docs/agents/tools/ledger-lint.py`
- Run test suite: `pytest`
- Run local stack: `docker compose up --build`
- Run smoke checks: `./scripts/smoke.sh`
