# WARP.md

This file provides guidance to WARP (warp.dev) when working with code in this repository.

Repository overview
- Current state: Only IDE metadata is present (.idea/). No application/source files, build configuration, or tests were found.
- No README.md detected.
- No agent/rules files detected (CLAUDE.md, .cursor/rules/, .cursorrules, .github/copilot-instructions.md).

Common commands
- Build: Not configured (no pyproject.toml, package.json, Makefile, or Dockerfile found).
- Lint: Not configured (no linter configs or package manager detected).
- Tests: Not configured (no test framework/config found).
- Run a single test: Not applicable until a test framework is added.

High-level architecture and structure
- There are currently no source directories (for example, src/, app/, or package modules) or test directories in the repository.
- Once code is added, organize it into clear modules and add corresponding configuration (for example, pyproject.toml for Python or package.json for Node). Update this file accordingly to reflect the actual architecture and commands.

Notes for future Warp instances
- After build/test tooling is introduced, update the “Common commands” section with exact commands (build, lint, test, and how to run a single test), and summarize the top-level modules and how they interact.
- Re-run a repository scan to pull in any new README or tool-specific rules so they can be reflected here.

