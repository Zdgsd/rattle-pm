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
| `add URL[@TAG]` | Edit `rattle.toml`, resolve from Rattlery or via `git ls-remote`, fetch into `.rattle/store/`, write `rattle.lock` |
| `install [--frozen]` | Resolve + fetch everything; write or verify the lock |
| `path NAME` | Print a locked package's store directory |
| `check [FILES...]` | Run the prebuilt antt over every AnTT twin, print receipts, record them in `rattle.toml` (`--json`, `--quiet`, `--no-write`; exit 1 on any rejection) |
| `proof-status [--json]` | Render the verdict table: what proved what (`✓` / `◌` / `✗`) |

A dependency in this v0 prototype is a Git repo with `vX.Y.Z` tags, so git alone needs no index server. This is not intended to compete with hosted registries; the longer-term question is how registries can consume portable proof evidence.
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

For a `github.com` or `gitlab.com` version tag, [Rattlery](https://rattlery.dev) is a verified source beside git. The
archive is used only if its SHA-256 is in Rattlery's log, signed by the hub and witness keys pinned in the script. The
server is not trusted, those two keys are, and Rattlery holds both. For a Rattlery row, `rev` is that SHA-256. If the
lookup of a new dependency fails, the git tag is used. A failed check stops the command. `install` keeps a git URL on
git. Rattlery learns the name and version of each new dependency it is asked about, private ones too.

`RATTLE_PM_RATTLERY=off` resolves new and retagged dependencies from git. Rows already locked to Rattlery stay, and are
still downloaded and checked there when the store lacks them. The variable also takes another address to ask.

Not checked: the post-quantum signatures, who published a version, whether the archive equals the git tag, whether others
see the same log, yanks or disputes after locking, and any result of Rattlery proving a package again, so a package
without `rattle.toml` shows as unproved. The index is unsigned, so a hub can hide a version from a first `add`. A first lock
warns when Rattlery's operator imported the version and its author did not publish it. A new key needs a new version of
this script.

## Help wanted

The v0 workflow needs testing against real packages, especially fresh clones, lockfile
reproducibility and frozen installs ([issue #1](https://github.com/Zdgsd/rattle-pm/issues/1)).
The proof-evidence receipt needs design review before implementation ([issue #4](https://github.com/Zdgsd/rattle-pm/issues/4)).

Python ≥ 3.11, git, nothing else. The real CLI will live in the compiler (`cli/rattle/src/`),
written in Rattle — this prototype validates the format and workflow first.

---

## `cargo-rattle` — the command half

[rfcs/0000-packages.md](https://github.com/openrattleorg/rattle/blob/main/rfcs/0000-packages.md)
names the package manager **Buzztail** in the RFC and splits it in two: the
*fetch half* inside Bazel (`rattle/bazel/crates.bzl`, by @AlxcBTW) reads a
package's manifest as data, checks the archive's `sha256`, and proves the
crates from their source; the *command half* is what an author and a program
actually run. Per [NAMING.yaml](https://github.com/openrattleorg/rattle/blob/main/NAMING.yaml)
the command half is `cargo-rattle` (Cargo runs any `cargo-NAME` on `PATH` as
`cargo NAME`), so the commands below read `cargo rattle <command>`:

```console
$ cargo rattle pack                    # make NAME-VERSION.zip from this folder; print its sha256
$ cargo rattle add <archive-url>       # download it, check it, read the manifest inside, write the entry
$ cargo rattle add http                # resolve through the index: highest live version, requires pulled
$ cargo rattle update [--check]        # re-resolve every locked package; --check exits nonzero when stale
$ cargo rattle audit                   # check the lock file against the index
$ cargo rattle proof-status            # the verdict table: what proved what
```

| Command | Does |
|---|---|
| `pack [FOLDER]` | Build `NAME-VERSION.zip` with the one top folder Bazel expects and the `Rattle.json` at its root; print the `sha256` to upload with the release. Synthesises a manifest from `rattle.toml` + `BUILD.bazel` when none exists, and names a package by its *crate*, not by its repo (which may carry a dash). |
| `add URL` | Download the archive (`https://` or `file:///`), check its `sha256`, read the `Rattle.json` inside, and write `{name: {version, url, sha256}}` into the program's `Rattle.json`. No lock file: Bazel fetches and checks at build time, so nothing here has to be believed. |
| `add NAME[@VERSION]` | Resolve through the index (a folder or URL holding `config.json` plus `packages/<prefix>/<name>.json`, the format of `rfcs/0000-package-index.md`): the highest live version, or the requested one; yanked versions are skipped; the archive's `sha256` and size are checked against the index's line; `requires` are resolved recursively at the least version that meets each constraint. `--index` points at a folder or URL; the default is the vectors' valid index, so `cargo rattle add http` works out of the box. |
| `update [--check] [--quiet]` | Re-resolve every locked package against the index. `--check` exits nonzero when one is stale, without updating. A lock on a yanked version still builds — the build reads the lock, not the index. |
| `audit` | Check the lock file against the index: present, live, `sha256` and size matching. Exits nonzero on anything needing attention. |
| `proof-status [--json]` | Render the verdict table from `rattle.toml`'s `[proof]` receipts. |

## `contract-diff` — the compatibility question

SemVer says "major broke something," but not *which guarantee* broke or *why*.
`contract-diff` answers it with proofs. Given an old and a new release folder,
it reads each release's contract — a pair of predicates `<name>_req`
(precondition) and `<name>_ens` (postcondition) — and, for every declaration
both share, generates the two AnTT obligations a SemVer checker needs and
checks them with `omega`:

```console
$ contract-diff old/ new/
Shared contracts: widen

  ✓ widen_o1           proved
  ✗ widen_o2           unproved  — the goal fails, at `n` = 1, `r` = 0

Upgrade verdict: BREAKING
```

- **O1 (precondition refinement).** Does the new release accept every input
  the old one did? A widened precondition (`n < 100` → `n < 200`) proves; a
  tightened one fails, with the counterexample antt finds.
- **O2 (postcondition preservation).** Does a caller relying on the old
  promise still get it? Weakening `n ≤ r` to `n ≤ r + 1` fails at `r = 0`.

A declaration only in the new release is an addition, never a break; one only
in the old is lost and makes the upgrade BREAKING. The `--json`/`--receipt`
form binds the verdict to the sha256 of each version's `Lib.antt`, so a receipt
is a record of what was judged, not a signed attestation.

What v1 does *not* do: it reads only simple `(x : A)` binders over `ℕ` (a
domain it doesn't recognise makes the obligation `incomplete`, not proved), and
it checks that the new contract *refines* the old, not that either is
meaningful — if both releases promise nothing, O2 passes vacuously. It answers
"does the new refine the old," nothing more.

## `contract-mutate` — contract mutation testing

Socialpranker's mutation experiment (#355) mutates implementations.
`contract-mutate` mutates *contracts*: for each contract it generates six
mutants (delete/weaken/tighten the precondition, delete/weaken/tautologise
the postcondition), runs `contract-diff old mutant` on each, and classifies
caught / survived / skipped. The first finding, on the demo contracts:

```
  ✗ widen.delete-ens             caught
  ✗ widen.delete-req             caught
  ✗ widen.tautology-ens          caught     — the goal fails, at `n` = 1, `r` = 0
  ✗ widen.tighten-req            caught     — the goal fails, at `n` = 50
  ✗ widen.weaken-ens             caught     — the goal fails, at `n` = 1, `r` = 0
  → widen.weaken-req             survived
```

Weakening a precondition is the only survivor: the new release still accepts
every old input, so O1 proves and the lost guarantee is invisible to the
SemVer check. That is the contract-level twin of `Set::len` — a trivial
change satisfies a nontrivial contract, and only a proof obligation notices.

## `contract-census` — what shape are the guarantees?

`contract-mutate` can only weaken a guarantee it understands, and "weaken"
means something different for an equation (`result ≡ E`) than for a bound
(`n ≤ r`). `contract-census` says what the shipped declarations actually
carry: it walks every `.rt` file, reads each block contract, and classifies
every ensures clause.

Exact census over the tree at 3237c14 (49,029 ensures clauses; 22,972 named,
26,057 unnamed):

| shape | count | share | meaning |
|---|---|---|---|
| predicate | 25,578 | 52% | a relation among arguments |
| equation | 17,577 | 36% | `result ≡ E` — the strongest guarantee |
| implication | 3,454 | 7% | hypothesis-style guarantee |
| bound | 2,420 | 5% | relational bound — contract-diff's shape |

The census also reads the clause kinds beyond requires/ensures:
`requires` 27,807, `panics_only_if` 9,765, `total_if` 8,563, `spec` 871,
`ghost` 471, `always` 453, `requires*`/`ensures*` (raw memory) 1,212,
`canceled` 13 — per REFERENCE.md, a clause may be **named**
(`ensures sum { … }`, goal `returns-clause-sum`), and a fn may carry several.

This confirms the applicability survey (#355) quantitatively: contract-diff's
relational-bound model fits 5% of shipped ensures clauses; equations and
predicates together are 88%. A shape-appropriate mutation harness has to know
which guarantee it is weakening, and must address named clauses by label, not
by position.

## `contract-read` — read the dominant form

`contract-read` turns each `.rt` block contract into a structured record:
`fn`, parsed `params` (with `self` and destructuring patterns handled),
`returns`, and every clause with its `kind`, `label`, `body`, and `shape`.
It is the first v2 tool — the step that lets contract-diff and
contract-mutate read the dominant form instead of the `_req`/`_ens` shape
none of the shipped examples use.

## `contract-mutate-rt` — the prover verdicts each mutant

`contract-mutate` (v1) asked a SemVer check whether a contract change was
compatible. `contract-mutate-rt` asks the **prover**. It reads each clause of
a crate's `.rt` contracts (via `contract-read`), generates two mutants per
clause — `drop` (delete the clause) and `false` (replace the body with `⊥`) —
copies the whole crate under `build/mutants/`, rebuilds with bazel, and
reports SURVIVED (the mutant builds — the proof cannot tell it from the
original), CAUGHT (the build fails), or NO-OP.

Clauses are addressed by label, per REFERENCE.md: `fn.kind.label`, or
`fn.kind.value` when unnamed.

    contract-mutate-rt TREE CRATE [--keep] [--json] [--only FN] [--target T]

Verified on the shipped crates at 3237c14 (288 mutants total):

| crate | mutants | survived | caught | no-op |
|---|---|---|---|---|
| `tests/programs/by_hand/clauses` | 42 | 14 | 27 | 1 |
| `examples/chunks` | 18 | 0 | 18 | 0 |
| `examples/exprc` | 106 | 0 | 106 | 0 |
| `examples/rounding` | 50 | 0 | 50 | 0 |
| `examples/ray_tracer` (`plain/plain`) | 66 | 0 | 66 | 0 |
| `examples/zlib` (`variants/faster/codec`) | 6 | 0 | 6 | 0 |

Every shipped example is fully pinned: 246 mutants, all caught. The only
survivors are in the by_hand clause-kind showcase, and they are structural:
`wait.total_if { forever ≡ false }` survives a drop because the `while
forever {}` body makes totality moot, and `halves.requires.small` survives
a drop because no caller passes n ≥ 100. A surviving clause is either
redundant at its use sites or pinned only by something outside the crate.

Crate families (ray_tracer, zlib) put their targets in sub-crates; `--target`
picks one and the mutant scope follows it, so a family run mutates only that
sub-crate's `.rt` files.

## One tool, two names

`rattle-pm` and `cargo-rattle` are **one tool**, not two products: the same package
manager at two stages of the RFC. `rattle-pm` is the lockfile-first prototype
(`new`, `install --frozen`, `path`, `check`); `cargo-rattle` is the command half
named in the RFC (`pack`, `add`, `proof-status`), and it absorbs the prototype's
`add`/`proof-status` under the cargo-rattle shape. The name on main wins. There is
no plan to maintain two CLIs — if you came for one, you found it.

The index (`cargo rattle add http`), publishing CI, and the website are the next steps
(openrattleorg/rattle#405). Step 2 of #405 shipped: `add NAME[@VERSION]`,
`update` and `audit` resolve against the index format of
`rfcs/0000-package-index.md`; what remains is the index itself growing real
packages. The command half now also lives upstream as
[openrattleorg/rattle#513](https://github.com/openrattleorg/rattle/pull/513)
(`stack/cargo-rattle`), so the two halves of one design ship together.