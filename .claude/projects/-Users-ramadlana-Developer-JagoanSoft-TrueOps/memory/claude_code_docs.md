---
name: Claude Code Documentation
description: Comprehensive guide created from .cursor/rules/ — read for feature development, architecture, testing, and debugging
type: reference
---

## Documentation Files Created

1. **.claude/CLAUDE.md** — Complete guide (2000+ lines)
   - Architecture and three-layer pattern
   - Feature development step-by-step workflow
   - Anti-patterns and forbidden patterns
   - Logging, testing, Alpine.js, performance rules
   - Debugging hotspots
   - Common git workflow

2. **.claude/QUICK_REFERENCE.md** — One-page cheat sheet
   - Feature checklist (9 steps)
   - Code templates (blueprint, app_db, forms, tests)
   - Quick commands
   - Debugging table

## Source Material

Synthesized from `.cursor/rules/`:
- `architecture.mdc` — Three-layer blueprint → app_db → ORM flow
- `feature-development.mdc` — 10-step feature insertion path
- `testing.mdc` — Unit vs integration tests, fixtures, patterns
- `debugging.mdc` — Logging, audit trails, diagnostic patterns
- `performance.mdc` — Query optimization, N+1 prevention, pagination
- `maintainability.mdc` — Function design, naming, anti-overengineering
- `observability.mdc` — Logging infrastructure, audit logging
- `refactoring.mdc` — Safe refactoring process, rename safety
- `spec-driven.mdc` — Spec before code rule
- `agents.mdc` — Points to AGENTS.md as source of truth

## When to Use

- **Before starting any task**: Skim `.claude/QUICK_REFERENCE.md`
- **Implementing new feature**: Follow steps in `.claude/CLAUDE.md` Section "Feature Development Workflow"
- **Debugging an issue**: Use ".claude/CLAUDE.md" section "Debugging Hotspots"
- **Code review**: Check ".claude/CLAUDE.md" section "Key Anti-Patterns"
- **Writing tests**: Copy templates from ".claude/QUICK_REFERENCE.md"

## Key Rules to Remember

1. **Write SPEC before code** for non-trivial changes
2. **Never skip layers**: Route → app_db → ORM → template
3. **Always use structured logging** (no `print()`)
4. **Alpine directives need `x-data`** on parent (else silent failure)
5. **Separate read from write functions** in app_db
6. **Audit log security events** (user CRUD, role changes, etc.)
7. **Test before declaring done** (pytest, ruff, compileall)
8. **Never drop/rename DB columns** without migration plan

## Note

These docs exist only in `.claude/` for Claude Code use. The `.cursor/rules/` files are Cursor IDE-specific and take precedence in Cursor. For project governance, consult **AGENTS.md** at repo root.
