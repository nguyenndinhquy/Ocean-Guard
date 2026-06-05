# ADR 0001: Record Architecture Decisions

> Purpose: Define how this project records important architecture decisions.
> Use when: Adding, reviewing, or superseding an ADR.

**Status:** ACCEPTED
**Date:** 2026-05-25

## Context

Ocean Guard has several deliberate trade-offs: single-node runtime, DuckDB instead of a database server, TCP instead of a broker, and H3 instead of PostGIS. If these choices are only discussed in chat or scattered notes, future humans and LLM agents may re-open the same debates or assume the wrong architecture.

## Decision

Use Architecture Decision Records (ADRs) for major technical choices.

- Store ADRs in `docs/adr/`.
- Name files as `XXXX-short-slug.md`.
- Keep each ADR short: context, decision, consequences.
- Treat `ACCEPTED` ADRs as stable history. If a decision changes, create a new ADR or clearly mark the old ADR as superseded.

## Consequences

- Positive: Humans and LLMs can quickly understand why the system is shaped this way.
- Positive: Repeated architecture debates are reduced.
- Trade-off: Major pivots require a small documentation update.
