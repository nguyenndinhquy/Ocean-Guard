# Agent Roles

| Agent           | Role                                                       | When to use                                                       |
| --------------- | ---------------------------------------------------------- | ----------------------------------------------------------------- |
| **Claude Code** | Plan Mode + core implementation + deep review before merge | Hard features, multi-file refactors, business logic, architecture |
| **Grok Build**  | Parallel execution via subagents + worktree isolation      | Safe-file tasks from approved plan.md, UI iteration, scaffolding  |
| **Codex**       | Single-file implementation + mandatory verify loop         | Bounded safe-file tasks, test generation, script fixes            |

> **Scope rule:** Grok and Codex stay in safe files only. Claude reviews all diffs before merge into core files.
> See `context/TASK_BOARD.md` for active thread assignments and `docs/ai-handoff.md` for thread summaries.

---

# Session Start Protocol

**Every new session MUST load context in this order before writing any code:**

1. Read `context/STATE.md` — current stage, implemented components, task list (pick `[~]` or highest P0 `[ ]`)
2. Read `context/RULES.md` — coding rules, scope constraints, business logic
3. Load task-specific docs per the table below

**Context router — load only what the task needs:**

| Task type                | Also read                                                                            |
| ------------------------ | ------------------------------------------------------------------------------------ |
| Rust simulator           | `docs/implementation/sim-rust-state.md`, `context/SPEC.md` (wire protocol section)   |
| Python processor         | `docs/implementation/processor-py-state.md`, `context/SPEC.md` (compliance + schema) |
| Dashboard                | `docs/implementation/dashboard-state.md`, `context/SPEC.md` (schema section)         |
| Data / seeds / geo       | `context/SPEC.md`, `processor-py/config.py`                                          |
| Architecture / decisions | `docs/adr/`, `context/RULES.md` (decisions table)                                    |
| Thesis / defense         | `context/THESIS.md`, `docs/thesis/`                                                  |
| Review Codex diff        | `docs/ai-handoff.md` (latest entry) + run `git diff HEAD`                            |

**Before implementing or refactoring:**

1. Run `git status` to check working tree state
2. If **clean** → proceed with implementation
3. If **dirty** (uncommitted changes exist) → stop and ask owner what to do with them. Only create a checkpoint commit if owner explicitly says to. Do not blindly stage unknown changes.
4. `git push` only when owner explicitly requests it

**Before writing any code — enter Plan Mode:**

1. Mô tả sơ bộ từng phần sẽ thay đổi: file nào, logic nào, tại sao
2. Nếu có điểm chưa rõ (behavior, edge case, scope) → hỏi owner trước, không tự giả định
3. Chờ owner trả lời và xác nhận plan trước khi exit Plan Mode và viết code
4. **Nếu task sẽ được giao cho Grok Build hoặc Codex:** lưu plan ra file trước khi exit:
   `docs/plans/YYYY-MM-DD-<task-slug>.md` theo template tại `docs/plans/_template.md`.
   Grok Build đọc file này qua `/plan @docs/plans/<file>.md` — không đọc được conversation.

**After finishing work in a session — mandatory:**

1. Mark task `[x]` (done) or `[v]` (verified) in `context/STATE.md`
2. Update "Last updated" date in `context/STATE.md`
3. Update `docs/implementation/<component>-state.md` if behavior changed
4. Update `docs/spec/` if a contract changed
5. If this was a Codex thread: update `context/TASK_BOARD.md` thread status + append entry to `docs/ai-handoff.md`
6. Commit: `git add -A && git commit -m "feat/fix: [task name]"`

---

<!-- code-review-graph MCP tools -->

# MCP Tools: code-review-graph

**IMPORTANT: This project has a knowledge graph. ALWAYS use the
code-review-graph MCP tools BEFORE using Grep/Glob/Read to explore
the codebase.** The graph is faster, cheaper, and gives
you structural context (callers, dependents, test coverage) that file
scanning cannot.

## When to use graph tools FIRST

- **Exploring code**: `semantic_search_nodes` or `query_graph` instead of Grep
- **Understanding impact**: `get_impact_radius` instead of manually tracing imports
- **Code review**: `detect_changes` + `get_review_context` instead of reading entire files
- **Finding relationships**: `query_graph` with callers_of/callees_of/imports_of/tests_for
- **Architecture questions**: `get_architecture_overview` + `list_communities`

Fall back to Grep/Glob/Read **only** when the graph doesn't cover what you need.

First inspect only. Do not modify files.
Explain the root cause and propose a minimal patch.

### Key Tools

| Tool                        | Use when                                               |
| --------------------------- | ------------------------------------------------------ |
| `detect_changes`            | Reviewing code changes — gives risk-scored analysis    |
| `get_review_context`        | Need source snippets for review — token-efficient      |
| `get_impact_radius`         | Understanding blast radius of a change                 |
| `get_affected_flows`        | Finding which execution paths are impacted             |
| `query_graph`               | Tracing callers, callees, imports, tests, dependencies |
| `semantic_search_nodes`     | Finding functions/classes by name or keyword           |
| `get_architecture_overview` | Understanding high-level codebase structure            |
| `refactor_tool`             | Planning renames, finding dead code                    |

### Workflow

1. The graph auto-updates on file changes (via hooks).
2. Use `detect_changes` for code review.
3. Use `get_affected_flows` to understand impact.
4. Use `query_graph` pattern="tests_for" to check coverage.
