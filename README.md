# rattle-pm

[![Tests](https://github.com/Zdgsd/rattle-pm/actions/workflows/tests.yml/badge.svg)](https://github.com/Zdgsd/rattle-pm/actions/workflows/tests.yml)

A package manager for [Rattle](https://github.com/anthropics/rattle) — v0 prototype.
**Lockfile first, registry later.**

```console
$ rattle-pm new greeter --lib        # scaffold a crate (git init + tag included)
$ cd greeter
$ rattle-pm add https://github.com/Zdgsd/rattle-json@v0.1.0
$ rattle-pm install --frozen         # CI mode: fails when the lock is stale
$ rattle-pm path rattle-json         # where the store keeps it
$ rattle-pm check                    # run the prebuilt antt over the twins, record receipts
```

| Command | Does |
|---|---|
| `new NAME [--lib]` | Scaffold `rattle.toml`, `BUILD.bazel`, `src/`, `specs/`, `proofs/`, git init + tag |
| `add URL[@TAG]` | Edit `rattle.toml`, resolve via `git ls-remote`, fetch into `.rattle/store/`, write `rattle.lock` |
| `install [--frozen]` | Resolve + fetch everything; write or verify the lock |
| `path NAME` | Print a locked package's store directory |
| `check [FILES...]` | Run the prebuilt antt over every AnTT twin, print receipts, record them in `rattle.toml` (`--json`, `--quiet`, `--no-write`; exit 1 on any rejection) |
| `proof-status [--json]` | Render the verdict table: what proved what (`✓` / `◌` / `✗`) |

A dependency in this v0 prototype is a Git repo with `vX.Y.Z` tags, so the workflow needs no index server. This is not intended to compete with hosted registries; the longer-term question is how registries can consume portable proof evidence.
The lock pins the exact revision *and* a canonical package-tree hash. Paths are encoded with
POSIX separators, file paths and contents are length-framed, and the full SHA-256 digest is
stored. Git metadata is excluded. Regression tests cover stable hashes across roots, metadata
exclusion, and path/content changes. The `proved` field is a Rattle-specific
declaration about the package; it is not, by itself, evidence that a verifier has run.

Design and porting strategy: [STRATEGY.md](STRATEGY.md), [PORTING.md](PORTING.md).

## Proof-status caveat

`proof-status` displays the `proved` and `[proof]` metadata written in package manifests.
It does not independently verify a dependency or certify that its checker receipt is current.
Use `rattle-pm check` to run the local AnTT checker over the current project's spec files.
That command records a receipt in `rattle.toml`; the receipt is a record of that run, not a
signed provenance attestation.

## Registry interoperability

The package manager prototype focuses on exact revisions, reproducible local installs and
checker evidence. It does not host a registry. The next design task is a registry-independent
receipt format that binds a checker result to the package revision, spec files and checker
identity without pretending that manifest metadata is verification: [issue #4](https://github.com/Zdgsd/rattle-pm/issues/4).

## Help wanted

The v0 workflow needs testing against real packages, especially fresh clones, lockfile
reproducibility and frozen installs ([issue #1](https://github.com/Zdgsd/rattle-pm/issues/1)).
The proof-evidence receipt needs design review before implementation ([issue #4](https://github.com/Zdgsd/rattle-pm/issues/4)).

Python ≥ 3.11, git, nothing else. The real CLI will live in the compiler (`cli/rattle/src/`),
written in Rattle — this prototype validates the format and workflow first.