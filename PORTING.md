# Porting a Rust package to Rattle — the four-rung ladder

_A companion to [STRATEGY.md](STRATEGY.md). Every rung is useful on its own; a port never has to
be big-bang. The ladder is how "port packages and frameworks, up to a fully agentic framework"
becomes a sequence of small, shippable steps._

## The ladder

### Rung 0 — FFI shim (minutes)

Call the Rust crate as-is. `bazel/foreign.bzl`'s `compile_shims` wraps a Rust/C library; the
Rattle crate calls through a shim, and the foreign function's contract is taken **as an axiom**
(GUIDE.md → Verified FFI). A program that foreign code calls into needs `proved = False`.

Use when: the crate is stable, large, or not worth porting (mimalloc, llvm-libc, postgresql
client). The 27 crates in `library/third_party/` are the pattern — some are real ports, some are
placeholders waiting for one (tokio is LICENSE-only today).

### Rung 1 — Dialect port (hours)

Copy the Rust source in, keep it `.rs` (or add `#![dialect(Rust)]`). It compiles and runs **today**
with ordinary verdicts — overflow panics, indexes check, floats may be NaN (tests/dialect/README.md).
The code is proved *safe* but has no spec; only tests check what it does.

Use when: you want the crate in Rattle now, with fast code. This is almost certainly how the
existing third_party ports started. The manifest says `proved = false`.

### Rung 2 — Contracts (days)

Rename files to `.rt`, add `ensures`/`requires` to the public functions. The compiler generates
proofs for safe code automatically; you answer what it leaves (the rattle skill's loop:
`bazel run //PKG:NAME.dev` → open goals → invariants → lemmas). The crate is now *safe by
contract*, not just by verdict.

Use when: the crate's behavior matters beyond its tests — collections, parsers, protocols.

### Rung 3 — Full proofs (weeks)

`specs/` definitions, `proofs/` with invariants and lemmas, `lemmas/` exported for other crates.
The crate is fully verified; its `proved = true` is a fact other crates can rely on.

Use when: the crate is core — the framework's tool loop, the provider API's types, anything a
million agent-sessions will run through.

## What the agentic framework needs first

The opencode-port flagship (STRATEGY.md §5 Phase C) needs four things the standard library
**lacks today** (GUIDE.md → What is missing: *"it lacks their rarer methods and can't start a
process"*):

| Need | Rung to start at | Notes |
|---|---|---|
| **JSON** parse/emit | Rung 2 | Small, pure, perfect first proof target; every provider API call passes through it |
| **HTTP client** | Rung 1 → 2 | Needs sockets; `os::linux` has some syscalls but no `mmap`/`io_uring` yet |
| **Process spawn** | Rung 1 | The tool loop runs tools as processes; today std can't start one |
| **TTY / raw mode** | Rung 0–1 | The TUI is the one module that may stay unproved forever |

So the first three framework dependencies are also the first packages the package manager should
carry: port them as real repos, install them with `rattle add`, and the framework's
`rattle.toml` becomes the demo.

## The agent harness is the porting engine

Rattle ships two Agent Skills (the `rattle` and `antt` skills in this profile came from the repo's
`skills/`). The proof loop — write spec, `bazel run NAME.dev`, read open goals, add lemmas — is
exactly the loop an agent runs. HN's sharpest read was that the real audience is the agent, not
the human reader; the ladder is written so an agent can climb it one rung per session:

- Rung 1 is a mechanical rename + `proved = false`.
- Rung 2 is contracts from the Rust crate's doc comments.
- Rung 3 is the skill's existing loop, unchanged.

**Porting a framework = installing its dependencies at the right rung, then proving the core.**
That is what makes "transferring to a fully agentic Rattle framework" easy: the framework is just
a `rattle.toml` whose `[dependencies]` are the ladder, and whose `[package] proved` climbs from
`false` to `true` module by module.