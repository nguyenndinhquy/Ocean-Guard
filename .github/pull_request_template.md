## Summary

<!-- What does this change and why? -->

## Components touched

- [ ] sim-rust
- [ ] processor-py
- [ ] dashboard
- [ ] scripts / benchmarks
- [ ] docs

## Checklist

- [ ] Tests pass locally (`python -m unittest discover -p "test_*.py"` in `processor-py/`, `cargo test` in `sim-rust/`)
- [ ] No `.unwrap()` added in Rust network/runtime paths
- [ ] No `pandas` added in `processor-py/` (Polars only)
- [ ] Specs updated if the wire protocol, schema or compliance rules changed (`docs/spec/`)
- [ ] `context/STATE.md` / `docs/implementation/` updated if behaviour changed
