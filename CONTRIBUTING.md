# Contributing to Ocean Guard

Thanks for your interest! This is a graduation-thesis project, so the scope is
deliberately narrow: a single-node data-engineering pipeline.

## Scope

Ocean Guard intentionally avoids Kafka, Kubernetes, React and microservices.
Proposals that change this should start as an issue and an ADR in [`docs/adr/`](docs/adr).

## Development setup

See [Getting Started](README.md#-getting-started). Seed files under `data/seeds/`
and geo files under `data/geo/` are not committed; ask the maintainer for them.

## Coding rules

| Layer | Rule |
| --- | --- |
| Rust | No `.unwrap()` in network/runtime paths — return `Result`. |
| Python (`processor-py/`) | Use `polars`; `pandas` is not allowed there. |
| Style | Short and readable; comment only non-obvious logic. |

The full rule set lives in [`context/RULES.md`](context/RULES.md), and the
protocol / schema / compliance contracts in [`docs/spec/`](docs/spec).

## Workflow

1. Branch from `main` (`feat/...`, `fix/...`, `docs/...`).
2. Keep commits focused; use [Conventional Commit](https://www.conventionalcommits.org/) prefixes (`feat:`, `fix:`, `docs:`, `refactor:`, `test:`).
3. Run the tests:
   ```bash
   cd processor-py && python -m unittest discover -p "test_*.py"
   cd sim-rust && cargo test
   ```
4. Open a pull request and fill in the template. CI must be green before merge.
