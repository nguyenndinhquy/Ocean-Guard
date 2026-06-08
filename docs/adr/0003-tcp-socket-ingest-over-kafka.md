# ADR 0003: TCP Socket Ingestion Over Kafka

> Purpose: Record why Ocean Guard uses direct TCP ingestion instead of Kafka or RabbitMQ.
> Use when: Discussing ingestion architecture, broker scope, or runtime simplicity.

**Status:** ACCEPTED
**Date:** 2026-05-25

## Context

Ocean Guard runs as a single-node graduation project. The simulator and processor run on the same machine, and the main requirement is to move AIS-like messages from Rust to Python with low latency and minimal setup.

Kafka or RabbitMQ would add broker installation, extra runtime processes, ports, memory usage, and operational concepts that are unnecessary for the current scope.

## Decision

Use direct TCP sockets with newline-delimited JSON.

- `sim-rust` acts as TCP client.
- `processor-py` listens on `0.0.0.0:5000`.
- Each message is one UTF-8 JSON object terminated by `\n`.
- The simulator reconnects with exponential backoff when the processor is unavailable.

## Consequences

- Positive: Very small runtime footprint and easy local setup.
- Positive: The data path is direct and simple to explain in the thesis.
- Positive: No broker service is required for demos.
- Trade-off: There is no durable broker queue; if the processor is unavailable, delivery depends on simulator reconnect behavior rather than Kafka-style persistence.
