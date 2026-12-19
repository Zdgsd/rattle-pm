# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Fixed

- Package-tree hashes now use sorted POSIX-relative paths, length-framed path/content bytes, and the full 64-character SHA-256 digest. Git metadata is excluded; regression tests cover root independence, metadata exclusion, and path/content changes.

### Added

- `rattle-pm check [FILES...]` — runs the prebuilt antt over every AnTT twin under
  `specs/` (or named files), prints one receipt line per twin, and records the last
  receipt in `rattle.toml`'s `[proof] checked` field. Locates the checker via
  `$RATTLE_PM_ANN`, PATH, or `~/.local/bin/antt`. `--json`, `--quiet`, `--no-write`
  flags; exit 1 when any twin is rejected, so CI can gate on it. The twin checks
  first; the `.rt` code follows.
- `rattle-pm proof-status [--json]` — the verdict table: what this project proved and what
  every locked dependency proved (`✓ proved` / `◌ partial` / `✗ unproved`), with the receipts
  (proved declarations, open items, axioms, checking toolchain). The one field no other
  language's package manager has, now rendered instead of asserted.
- `[proof]` manifest section in `rattle.toml`: `proved`, `open`, `axioms`, `checked`.
  `dump_manifest` preserves it across `add`/`install` round-trips.

## [0.1.0] - 2026-12-19

### Added

- `rattle-pm` v0 prototype: `new`, `add`, `install` (`--frozen`), `path`.
- `rattle.toml` manifest format, with the Rattle-specific `proved` field.
- `rattle.lock` lockfile: exact revision + content hash per dependency.
- Git-first distribution: a package is a git repo with `vX.Y.Z` tags; resolution via
  `git ls-remote`. No registry server.
- `STRATEGY.md` — design, phases, decisions. `PORTING.md` — the four-rung porting ladder
  (FFI shim → dialect → contracts → full proofs) and what the agentic framework needs first.

### Known limitations (v0)

- `add` parses `URL[@TAG]` by right-splitting on `@`; scp-style git URLs (`git@host:x`) are not
  supported yet.
- No semver range resolution — exact pins only (by design: proofs are bytes).
- Per-project store only; no global cache.
- Bazel wiring is printed, not written into `MODULE.bazel`.

[Unreleased]: https://github.com/Zdgsd/rattle-pm/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/Zdgsd/rattle-pm/releases/tag/v0.1.0