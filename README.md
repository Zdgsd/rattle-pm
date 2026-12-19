# rattle-pm

A package manager for [Rattle](https://github.com/anthropics/rattle) — v0 prototype.
**Lockfile first, registry later.**

```console
$ rattle-pm new greeter --lib        # scaffold a crate (git init + tag included)
$ rattle-pm add https://github.com/Zdgsd/rattle-json@v0.1.0
$ rattle-pm install --frozen         # CI mode: fails when the lock is stale
$ rattle-pm path json                # where the store keeps it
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

A package **is a git repo** with `vX.Y.Z` tags — no registry server, no index, nothing to host.
The lock pins the exact revision *and* the content hash of the fetched tree, because a Rattle
package's proofs are part of its bytes. `proved = true|false` in the manifest is the one field no
other language's package manager has: it says whether the crate's proofs are part of its build.

Design and porting strategy: [STRATEGY.md](STRATEGY.md), [PORTING.md](PORTING.md).

Python ≥ 3.11, git, nothing else. The real CLI will live in the compiler (`cli/rattle/src/`),
written in Rattle — this prototype validates the format and workflow first.