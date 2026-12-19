# Rattle package manager — strategy & design

_Drafted Dec 19, 2026 (UTC). Grounded in live probes of `~/rattle-src` (anthropics/rattle @
`3237c14`, "Initial release", Dec 17 2026), the README's Open questions, and the fame plan
(`~/workspace/rattle-fame/STRATEGY.md`). Claims marked [unverified] are design intent, not probes._

## 0. Mission

Two things, one plan:

1. **A package manager for Rattle** — `rattle add`, lockfile first, registry later.
2. **A porting strategy** that makes moving Rust packages and frameworks into Rattle — up to a
   fully agentic framework — extremely easy. See [PORTING.md](PORTING.md).

## 1. What is on the record (all probed live)

| Fact | Evidence |
|---|---|
| The authors name the gap themselves | README → Open questions: *"Toolchain and package management: Rattle currently assumes a monorepo-like setup driven by Bazel and doesn't provide any package registry."* |
| GUIDE.md lists it too | `docs/GUIDE.md` → What is missing: *"We also don't have procedural macros, build scripts or a package manager."* |
| 27 hand-ports already exist | `rattle/library/third_party/` — abseil, hashbrown, itertools, mimalloc, rand_xoshiro, wide, wyhash, bstr, libm, postgresql, … **tokio is a LICENSE-only placeholder** |
| Ports wire in via symlinks | `library/std/src/error.rt -> ../../third_party/rust/std/src/error.rt` |
| External consumption = a Bazel module | `tests/outside/`: `bazel_dep(name = "rattle")` + `local_path_override` |
| Crates are identified by target name alone | `bazel/rules.bzl`: `TODO(crate-ids)` — two crates in one program can't share a name |
| An FFI path exists today | `bazel/foreign.bzl`: shims let a Rattle crate call Rust/C code (contract = axiom) |
| The CLI is written in Rattle itself | `compiler/cli/rattle/src/*.rt`; today it runs build steps (`build`, `link`, `verdict`, …), no `add`/`install`/`new` |
| This box can't build it | no bazel/bazelisk in PATH, no `rattle/build/`, 7 GB free disk (bootstrap wants ~100 GB) |
| The wave is contested | HN 506 pts, r/accelerate: *"Without the ability to utilize Rust libraries, it would be a complete failure from the start"* |

## 2. What "good" looks like

- `rattle add json@v0.1.0` fetches, locks and wires a package **in seconds**, offline-friendly
  afterwards (the store is a cache, the lock is truth).
- A Rust crate climbs into Rattle **rung by rung** (PORTING.md) — a port is never big-bang.
- A **fully agentic framework** (the opencode port) is just a dependency graph whose modules
  declare their verdict level, and whose core modules are proved.
- Lockfile committed → CI is `rattle-pm install --frozen && rattle build`. Reproducible builds
  (issue #13) fall out for free.
- Works **with and without Bazel**: `rattle build --unproved` already exists as the no-Bazel
  path; the package manager serves it first, Bazel wiring second.

## 3. The design

### 3.1 Manifest — `rattle.toml`

TOML, because cargo trained a generation on it and it stays readable:

```toml
[package]
name = "greeter"
version = "0.1.0"
targets = ["x86_64-linux"]     # today's only target; the field exists for tomorrow
proved = false                 # verdict level of THIS package (see PORTING.md)

[dependencies]
json = { git = "https://github.com/Zdgsd/rattle-json", tag = "v0.1.0" }
utils = { path = "../utils" }  # monorepo-style, no fetch
```

`proved` is the Rattle-specific field no other package manager has: it says whether the crate's
proofs are part of its build. It belongs in the manifest because it changes what `rattle build`
does, and in the lock because a dependency's proofs must not drift silently.

### 3.2 Lockfile — `rattle.lock`

Committed, generated, exact:

```toml
[[package]]
name = "greeter"
source = "git+file:///…/greeter?tag=v0.1.0"
rev = "abc123…"
hash = "sha256:…"      # content hash of the fetched tree
proved = false
```

- Pins the **exact revision and content hash**, not a semver range — ranges live in the manifest.
- `install --frozen` is the CI mode: fails when the lock is stale or missing.
- Hash pinning (Zig-style) over semver resolution for v0: a Rattle package's *proofs* are part of
  its bytes, so pinning harder than cargo is the honest choice. Semver ranges can come to the
  manifest side later without changing the lock.

### 3.3 Store — `.rattle/store/<name>@<rev>/`

Per-project, content-addressed by revision. A fresh clone + `rattle-pm install` reproduces every
byte. (Global cache shared across projects = v1 consideration; the layout is additive.)

### 3.4 Registry evolution — git-first

| Stage | What | When |
|---|---|---|
| **v0 (now)** | A package *is* a git repo with `vX.Y.Z` tags. `rattle add URL[@TAG]` resolves via `git ls-remote`. No infrastructure at all. | this session |
| **v1** | An **index repo**: a curated `registry.toml` mapping names → repos, like cargo's first index. `rattle add json` resolves through it. Discovery via GitHub topic `rattle-package`. | weeks |
| **v2** | A hosted registry with an HTTP API (crates.io shape) — only when there are enough packages to need one. | months |

This matches the fame plan's Tier L call: **lockfile first, registry later**. The index is cheap
because the manifest format doesn't change between stages — only how names resolve.

### 3.5 CLI surface

| Command | Does | v0 status |
|---|---|---|
| `rattle-pm new NAME [--lib]` | Scaffolds `rattle.toml`, `BUILD.bazel`, `src/`, `specs/`, `proofs/`, git init | **built** |
| `rattle-pm add URL[@TAG]` | Edits manifest, resolves, fetches, locks, prints the Bazel wiring hint | **built** |
| `rattle-pm install [--frozen]` | Resolves + fetches everything, writes/verifies the lock | **built** |
| `rattle-pm path NAME` | Prints where a locked package lives in the store | **built** |
| `rattle add …` (in the compiler CLI) | The same, written in Rattle, inside `cli/rattle/src/` | Phase B |
| `rattle publish` | Tag + push + index submit | Phase C |
| `rattle tree` / `rattle why` / `rattle proof-status` | Dependency graph, reverse deps, verdict report | later — `proof-status` is very Rattle |

The prototype (`rattle-pm`, Python, ~300 lines) exists to **validate the format and workflow**
today; Phase B ports it into the compiler CLI as verified Rattle code — the package manager
eating its own dog food is the story.

**One gap the `.rt` port will hit first**: `library/std` has no process spawn — `process.rt`
holds only `exit`, `id` and `ExitCode`, and GUIDE.md confirms std "can't start a process".
`rattle add` must run `git ls-remote` and `git clone`. Two ways out, both on the ladder:
an **FFI shim** (rung 0) for fork/exec, or `std::process::Command` becomes the ecosystem's
first library addition (rung 1). Either way the finding stands: *the package manager is the
first application that needs process spawn* — port it and the library grows with it.

### 3.6 The Bazel question (two sources of truth)

Today `MODULE.bazel` is the only manifest. Decision: **`rattle.toml` becomes the source of
truth; Bazel wiring is generated from it.** `rattle add` prints (and later writes) the
`bazel_dep` + `local_path_override` lines a Bazel user needs, pointing at the store. When the
compiler CLI lands, it reads `rattle.toml` directly for the no-Bazel path and generates the
Bazel graph for the Bazel path — one manifest, two backends.

## 4. The porting ladder

Four rungs, each useful on its own — the full write-up is [PORTING.md](PORTING.md):

0. **FFI shim** (`foreign.bzl`) — call the Rust crate as-is; contract = axiom; `proved = False`
   at the boundary. Zero porting effort.
1. **Dialect port** — copy the source, `.rs`/`#![dialect(Rust)]`, compiles and runs today,
   unproved. This is how the 27 third_party crates presumably started.
2. **Contracts** — rename files to `.rt`, add `ensures`/`requires`; the compiler's generated
   proofs cover safe code. The crate is now *safe*, maybe not yet *correct*.
3. **Full proofs** — `specs/`, `proofs/`, invariants, lemmas. The fully verified rung.

A framework climbs the ladder **module by module**: its TUI ships unproved, its provider-API
types and tool loop ship proved. "Fully agentic Rattle framework" = every module has a verdict,
and the verdicts are the marketing.

## 5. Phases

| Phase | What | Gate |
|---|---|---|
| **A — today** | Strategy + design (this doc), v0 prototype `rattle-pm`, dogfood with a toy package + consumer, porting-ladder doc | lock round-trips, `--frozen` catches drift |
| **B — next** | Port `rattle-pm` into the compiler CLI (`.rt`, verified); first framework-dependency ports: **JSON** and **HTTP client** (what the agentic framework needs first); publish the porting guide | a real package (`rattle-json`) installs via the git path end-to-end on a machine with bazel |
| **C — then** | Index repo + `rattle publish` + topic; **the opencode port** as the flagship: sessions, provider API, tool loop, TUI — climbing the ladder per module | the framework is installable via the package manager and proves its core |

## 6. What I am NOT doing (and why)

- **Not building a registry server yet.** 27 hand-ports and zero releases mean there is nothing
  to index; git-first is free and reversible.
- **Not forking the build system.** Bazel stays; the package manager wraps it, it doesn't replace it.
- **Not doing semver resolution in v0.** Exact pins first; the proof-bytes argument (§3.2) says
  harder pinning is correct, not just convenient.
- **Not waiting for Anthropic to answer.** "Not accepting contributions" means the ecosystem
  layer is ours to claim — same positioning as rattle-doctor.

## 7. Decisions (made, reversible)

1. **TOML manifest** (`rattle.toml`) over Starlark-native or JSON — human-readable, cargo-familiar,
   parses with stdlib `tomllib`.
2. **Git-first distribution** over an index-first design — no infrastructure until packages exist.
3. **Content-hash pinning** over semver resolution in the lock — proofs are bytes.
4. **Per-project store** over a global cache in v0 — reproducibility first; the layout allows a
   global cache later.
5. **`proved` as a first-class manifest field** — the one field no other language's package
   manager has, and the one that makes Rattle's story visible in every dependency graph.