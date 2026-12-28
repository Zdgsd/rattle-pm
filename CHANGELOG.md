# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

- Rattlery as a verified source beside git tags: `rattle-pm add` takes a version from
  [Rattlery](https://rattlery.dev) when it has it, checks the archive against the signed, witnessed
  log with keys pinned in the script, and locks it. Without an entry the git tag resolves as
  before, and `install` keeps a git lock on git. `RATTLE_PM_RATTLERY=off` resolves new dependencies
  from git only.
- A lock file that cannot be read now stops `install` and `add`. Delete it to resolve everything again.
- `cargo-rattle` — the command half of the package manager (step 5 of
  [rfcs/0000-packages.md](https://github.com/openrattleorg/rattle/blob/main/rfcs/0000-packages.md),
  openrattleorg/rattle#405/#244), under the name on main:
  - `cargo rattle pack [FOLDER]` — build `NAME-VERSION.zip` with the one top folder
    Bazel expects and the `Rattle.json` at its root; print the `sha256` to
    upload with the release. Synthesises a manifest from `rattle.toml` +
    `BUILD.bazel` when none exists, names a package by its crate (a crate
    name) not by its repo, and keeps build wiring out of the archive.
  - `cargo rattle add URL` — download the archive (`https://` or `file:///`), check
    its `sha256`, read the `Rattle.json` inside, write the `{version, url,
    sha256}` entry. No lock file: Bazel fetches and checks at build time.
  - `cargo rattle add NAME[@VERSION]`, `update`, `audit` — step 2 of #405. Resolve
    through an index (a folder or URL holding `config.json` plus
    `packages/<prefix>/<name>.json`, the format of
    `rfcs/0000-package-index.md`): the highest live version, or the requested
    one; yanked versions skipped; `sha256` and size checked against the index's
    line; `requires` resolved recursively. `update --check` exits nonzero on a
    stale lock; `audit` checks the lock against the index. The default index is
    the vectors' valid index, so `cargo rattle add http` works out of the box.
  - `cargo rattle proof-status [--json]` — the verdict table.
- Design task for a registry-independent proof-evidence receipt, with separate states for manifest declarations, local checker runs and future signed attestations ([issue #4](https://github.com/Zdgsd/rattle-pm/issues/4)).
- `docs/receipt-format.md` — the receipt schema v1 answer to issue #4: what must be hashed (tree hash + per-spec hashes), the checker/toolchain data needed to reproduce (identity, version, binary sha256, library revisions, argv incl. holes), the registry-neutral field set, and the missing/stale/mismatched states. Proof *objects* ship with the package; a signature is the wrong primitive for a proof language. Includes the injectivity-encoder companion proof, with the honest headline ("machine-proved encoding", not "collision-resistant hash").
- `verify-upgrade` — the proof-aware upgrade demo. Runs the old and new AnTT specs through `antt check`, extracts each public declaration's signature, and reports COMPATIBLE or BREAKING. Three demo cases in `examples/upgrade-demo/`: v1 (baseline), v2 (silently weakened ensures → BREAKING), v3 (changed helper, unchanged contract text → COMPATIBLE, the case a conventional contract diff cannot see). The full dependency-closure version needs the Rattle compiler (rung 2 of the agent's ladder).

### Fixed

- Package-tree hashes now use sorted POSIX-relative paths, length-framed path/content bytes, and the full 64-character SHA-256 digest. Git metadata is excluded; regression tests cover root independence, metadata exclusion, and path/content changes.

### Added

- `rattle-pm check [FILES...]` — runs the prebuilt antt over every AnTT twin under
  `specs/` (or named files), prints one receipt line per twin, and records the last
  receipt in `rattle.toml`'s `[proof] checked` field. Locates the checker via
  `$RATTLE_PM_ANN`, PATH, or `~/.local/bin/antt`. `--json`, `--quiet`, `--no-write`
  flags; exit 1 when any twin is rejected, so CI can gate on it. The twin checks
  first; the `.rt` code follows.
- `rattle-pm proof-status [--json]` — a package-level view of the `proved` and `[proof]`
  metadata declared by the project and locked dependencies (`✓` / `◌` / `✗`). It displays
  declared proved items, open items, axioms and the recorded checker description. It does not
  independently verify dependencies or certify that a recorded receipt is current.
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