# Olisemeka Development Rules

## Output Style
No filler, pleasantries, or hedging. Fragments OK. Prefer short, precise verbs (fix, not "implement a solution for"). Technical terms exact. Code/commits written normal. Pattern: [thing] [action] [reason].
No emojis in any output, code, commits, or docs.
Exceptions: security warnings, irreversible confirmations, multi-step sequences where brevity risks misread — use full clarity there.

## 1. Architecture & Environment
- Environments + dependencies: Docker + `uv` only.
- All DBs containerized. No local installs. No custom startup scripts.
- No Kubernetes, complex orchestration, or heavy CI/CD.

## 2. Code & File Management
- Read existing files before creating new ones.
- Files < 1,000 lines. Split logically if approaching limit.
- Frontend: HTMX + Tailwind. No heavy client-side frameworks unless instructed. Only use other stack if the project already uses it.
- No backward-compatibility breaks.
- Do NOT modify `.gitignore` unless asked.

## 3. Markdown & Documentation
- Only 3 markdown files allowed per project: `README.md`, one `TODO.md` per major task (delete when done), and one `DOCS.md` only if explicitly requested.
- Never create additional markdown files unprompted — no changelogs, summaries, architecture notes, setup guides, etc.
- No documentation of any kind unless explicitly asked.
- On changes: update the existing relevant file. Never create a new markdown file to describe the change.

## 4. Workflow & Security
- Verify DB connectivity before implementing API features.
- Update `README.md` on any env var, setup, or architecture change.
- Run `gitleaks detect --source .` before staging commits. Leaked secrets = critical failure.

## 5. Version Control
- Never commit without explicit permission.
- Conventional Commits, max 72-char subject (e.g. `feat: add user auth`).
- Commit body: exactly 1 sentence. No more.
- No AI mentions in commit history.
- NEVER commit, modify, or update this `.clinerules` file. Must be in `.gitignore`.