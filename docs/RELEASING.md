# Versioned Release Tutorial

This tutorial walks you through releasing a new version of TrueOps, whether it's a **bug fix** (patch) or a **new feature** (minor). We follow [Semantic Versioning](https://semver.org/): `MAJOR.MINOR.PATCH`.

| Type of change | Bump | Example |
|----------------|------|---------|
| Bug fix only | PATCH | 1.1.0 → 1.1.1 |
| New feature (backwards compatible) | MINOR | 1.1.1 → 1.2.0 |
| Breaking change | MAJOR | 1.2.0 → 2.0.0 |

---

## 1. Bug Fix Release (e.g. 1.1.0 → 1.1.1)

**Scenario:** You fixed a bug or a typo.

### Step 1 — Make your fix and commit
```bash
# Edit your files
git add -A
git commit -m "fix: correct typo on login page"
git push origin main
```

### Step 2 — Update CHANGELOG.md
Move items from `[Unreleased]` into a new section:
```markdown
## [Unreleased]

---

## [1.1.1] — 2026-03-15

### Fixed
- Correct typo on login page
```

Update the links at the bottom:
```markdown
[Unreleased]: https://github.com/ramadlana/TrueOps/compare/v1.1.1...HEAD
[1.1.1]: https://github.com/ramadlana/TrueOps/compare/v1.1.0...v1.1.1
```

### Step 3 — Update version in code
Edit `lib/version.py`:
```python
__version__ = "1.1.1"
```

### Step 4 — Commit and Tag
```bash
git add CHANGELOG.md lib/version.py
git commit -m "chore: release v1.1.1"
git push origin main

git tag -a v1.1.1 -m "Release v1.1.1"
git push origin v1.1.1
```

---

## 2. New Feature Release (e.g. 1.1.1 → 1.2.0)

**Scenario:** You added a new feature.

### Step 1 — Develop and commit your feature
```bash
git add -A
git commit -m "feat: add export to CSV"
git push origin main
```

### Step 2 — Update CHANGELOG.md
```markdown
## [Unreleased]

---

## [1.2.0] — 2026-03-16

### Added
- Export to CSV button on change management page
```

### Step 3 — Update version
Edit `lib/version.py`:
```python
__version__ = "1.2.0"
```

### Step 4 — Commit and Tag
```bash
git add CHANGELOG.md lib/version.py
git commit -m "chore: release v1.2.0"
git push origin main

git tag -a v1.2.0 -m "Release v1.2.0"
git push origin v1.2.0
```

---

## Quick Reference: Release Checklist

1. Make changes → commit → push.
2. Decide version: bug fix = **PATCH**, feature = **MINOR**.
3. Update `CHANGELOG.md` (new section + links at bottom).
4. Update `lib/version.py`.
5. `git add CHANGELOG.md lib/version.py`
6. `git commit -m "chore: release vX.Y.Z" && git push`
7. `git tag -a vX.Y.Z -m "Release vX.Y.Z" && git push origin vX.Y.Z`
8. (Optional) Create a GitHub Release via the web UI.

## If You Make a Mistake

**Wrong tag pushed?**
```bash
git tag -d v1.1.1
git push origin :refs/tags/v1.1.1
# Re-tag and push correctly
```

**Need to fix something after release?**
Create a new patch release (e.g. 1.1.2).
