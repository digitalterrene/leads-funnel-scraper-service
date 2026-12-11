# ADR-0000: Record Architecture Decisions

- **Status:** Accepted
- **Date:** 2026-12-11

## Context
We need a lightweight, version-controlled way to capture why key technical decisions were made in this repository so future engineers and AI agents do not reverse deliberate trade-offs.

## Decision
We will store Architecture Decision Records in `docs/adr/` using numbered Markdown files (`0001-kebab-case-title.md`) with sections: **Context**, **Decision**, **Consequences**, and **Alternatives Considered**.

## Consequences
- Every non-trivial architectural or contract change gets a short, durable record.
- ADRs are append-only; superseded decisions are marked `Superseded by ADR-XXXX` rather than deleted.
