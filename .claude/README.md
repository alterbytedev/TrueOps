# Claude Code Documentation for TrueOps

This directory contains guides created from the project's `.cursor/rules/` for use with Claude Code.

## Files

### [CLAUDE.md](CLAUDE.md) — Complete Reference (2000+ lines)
Full guide covering all aspects of TrueOps development.

**Contains:**
- Architecture (three-layer pattern: blueprint → app_db → ORM)
- Feature development workflow (9-step process)
- Code templates (blueprint, app_db, forms, modals)
- Logging and observability rules
- Testing patterns and fixtures
- Alpine.js and HTMX rules
- Performance optimization guidelines
- Debugging hotspots and solutions
- Git workflow
- Anti-patterns to avoid
- Verification checklist

**Read this for:**
- In-depth understanding of any topic
- Implementing a new feature (follow steps in order)
- Debugging a specific issue
- Code review guidelines

### [QUICK_REFERENCE.md](QUICK_REFERENCE.md) — One-Page Cheat Sheet
Quick lookup for common tasks.

**Contains:**
- Feature checklist (9 steps)
- Code templates (ready-to-copy)
- Quick commands (pytest, ruff, git)
- Never-do patterns
- Debugging table
- Verification checklist

**Read this for:**
- Quick answers before starting work
- Code templates to copy and adapt
- Rapid checklist before marking task done

## How to Use These

1. **Starting a new feature?**
   - Read "Feature Development Workflow" in CLAUDE.md
   - Use QUICK_REFERENCE.md for code templates

2. **Implementing a feature?**
   - Follow the 9-step checklist in QUICK_REFERENCE.md
   - Refer to CLAUDE.md for detailed rules on each layer

3. **Debugging a problem?**
   - Use the "Debugging Hotspots" table in both documents
   - Read logging and observability sections in CLAUDE.md

4. **Code review or refactoring?**
   - Check "Key Anti-Patterns" in CLAUDE.md
   - Verify "Verification Checklist" before marking done

5. **Need to write tests?**
   - Copy templates from QUICK_REFERENCE.md
   - Read "Testing" section in CLAUDE.md for detailed rules

## Source Material

These documents are synthesized from `.cursor/rules/` (Cursor IDE rules):

```
.cursor/rules/
├── architecture.mdc         → Architecture section in CLAUDE.md
├── feature-development.mdc  → Feature Development Workflow in CLAUDE.md
├── testing.mdc             → Testing section in CLAUDE.md
├── debugging.mdc           → Logging & Observability in CLAUDE.md
├── performance.mdc         → Performance section in CLAUDE.md
├── maintainability.mdc     → Anti-Patterns in CLAUDE.md
├── observability.mdc       → Logging section in CLAUDE.md
├── refactoring.mdc         → Refactoring Checklist in CLAUDE.md
├── spec-driven.mdc         → SPEC-before-code rule in CLAUDE.md
└── agents.mdc              → Points to AGENTS.md at repo root
```

## Remember

- **AGENTS.md is the source of truth** for project context, file maps, and high-signal routes
- **SPEC before code** for any non-trivial change
- **Three-layer architecture**: Route → app_db helper → ORM/SQL
- **Never skip layers** and never add layers
- **Verify before marking done**: pytest, ruff, compileall, manual test

## Quick Links

- **Project architecture**: Read "Architecture: The Three Layers" in CLAUDE.md
- **Add new feature**: Follow "Feature Development Workflow" in CLAUDE.md
- **Write tests**: See "Testing" section in CLAUDE.md or templates in QUICK_REFERENCE.md
- **Debug issue**: Use "Debugging Hotspots" table in QUICK_REFERENCE.md
- **Project context**: Read AGENTS.md at repo root

---

**Last Updated:** 2026-04-15
**Status:** Active and up-to-date with .cursor/rules/
