> **Scope:** Cross-agent workflow protocol — read by all LLMs (Claude, Grok, Codex).
> Project tech spec (commands, coding rules, docs index): `.claude/CLAUDE.md` (Claude Code only).

# Agent Roles

| Agent           | Role                                                       | When to use                                                       |
| --------------- | ---------------------------------------------------------- | ----------------------------------------------------------------- |
| **Claude Code** | Plan Mode + core implementation + deep review before merge | Hard features, multi-file refactors, business logic, architecture |
| **Grok Build**  | Parallel execution via subagents + worktree isolation      | Safe-file tasks from approved plan.md, UI iteration, scaffolding  |
| **Codex**       | Single-file implementation + mandatory verify loop         | Bounded safe-file tasks, test generation, script fixes            |

> Grok và Codex chỉ được chỉnh safe files. Claude review tất cả diff trước khi merge vào core files.
> Active tasks: `context/TASK_BOARD.md` · Thread summaries: `docs/ai-handoff.md`

---

# Session Start

Load theo thứ tự này trước khi viết bất kỳ dòng code nào:

1. `context/STATE.md` — task list, pick `[~]` hoặc P0 `[ ]` cao nhất
2. `context/RULES.md` — coding rules, scope constraints, business logic
3. Load thêm theo loại task:

| Task type                | Also read                                                                                                         |
| ------------------------ | ----------------------------------------------------------------------------------------------------------------- |
| Rust simulator           | `docs/implementation/sim-rust-state.md` (sim decisions + state), `context/SPEC.md` (protocol + schema)           |
| Python processor         | `docs/implementation/processor-py-state.md` (ingest/transform state), `context/SPEC.md` (protocol + schema)     |
| Dashboard                | `docs/implementation/dashboard-state.md` (UI component state + layer config), `context/SPEC.md` (query schema)  |
| Data / seeds / geo       | `context/SPEC.md` (DuckDB schema + field definitions), `processor-py/config.py` (runtime constants)             |
| Architecture / decisions | `docs/adr/` (decision records), `context/RULES.md` (scope constraints)                                          |
| Thesis / defense         | `context/THESIS.md` (defense requirements), `docs/thesis/` (source material)                                    |
| Review Grok/Codex diff   | `docs/ai-handoff.md` (latest handoff entry) + `git diff HEAD`                                                   |

---

# Pre-Implementation Checklist

**Git state trước tiên:**
- `git status` → nếu dirty, dừng lại và hỏi owner. Không gom changes không rõ nguồn gốc.
- `git push` chỉ khi owner yêu cầu rõ ràng.

**Plan Mode — bắt buộc trước khi viết code:**
1. Mô tả từng phần thay đổi: file nào, logic nào, tại sao
2. Nếu chưa rõ behavior/edge case/scope → hỏi owner trước, không tự giả định
3. Chờ owner xác nhận trước khi exit Plan Mode
4. Nếu task giao cho Grok/Codex → lưu plan ra `docs/plans/YYYY-MM-DD-<slug>.md`
   (dùng template tại `docs/plans/_template.md`; Grok đọc qua `/plan @docs/plans/<file>.md`)

---

# Post-Session Checklist

1. Mark task `[x]` (done) hoặc `[v]` (verified) trong `context/STATE.md`, cập nhật "Last updated"
2. Cập nhật `docs/implementation/<component>-state.md` nếu behavior thay đổi
3. Cập nhật `docs/spec/` nếu contract thay đổi
4. Nếu là Grok/Codex thread: update `context/TASK_BOARD.md` + append `docs/ai-handoff.md`
5. Commit: `git add <specific files> && git commit -m "feat/fix: [task name]"`

---

# MCP Tools: code-review-graph

**Dùng graph tools TRƯỚC Grep/Glob/Read.** Graph cho structural context (callers, dependents, test coverage) mà file scanning không có.

| Tool                        | Use when                                            |
| --------------------------- | --------------------------------------------------- |
| `detect_changes`            | Review code changes — risk-scored analysis          |
| `get_review_context`        | Source snippets cho review — token-efficient        |
| `get_impact_radius`         | Blast radius của một thay đổi                       |
| `get_affected_flows`        | Execution paths bị ảnh hưởng                       |
| `query_graph`               | Trace callers, callees, imports, tests              |
| `semantic_search_nodes`     | Tìm function/class theo tên hoặc keyword           |
| `get_architecture_overview` | High-level structure                                |
| `refactor_tool`             | Planning renames, tìm dead code                    |

Fallback sang Grep/Glob/Read chỉ khi graph không cover được.
