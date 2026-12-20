# RFC: the proof receipt — registry-independent proof evidence for Rattle packages

Status: proposal (issue #4). Schema v1, described here before implementation.

## Why this exists

The rattlebell alpha makes a hosted registry and install workflow a real
option. `rattle-pm` should not compete with that; the portable part is the
**receipt**: inspectable evidence that a specific package revision was checked
by a specific checker, so any machine — a registry, a CI system, a sceptic —
can re-check or at least see exactly what was claimed.

AnTT's whole point is that you do not have to trust claims. A signed
attestation is the wrong primitive for a package: a signature says *trust me*.
A receipt says *verify me*. So the receipt ships **the proof objects with the
package** where the checker's output is part of the evidence, and the only
trust question left is the checker's identity and version.

## The three states, kept distinct

1. **Declared** — the manifest says `proved = true`. Metadata display.
   (`rattle-pm proof-status` renders this today; it is not evidence.)
2. **Observed** — a checker ran on this machine and produced a receipt.
   Reproducible anywhere with the same inputs; this is what ships.
3. **Attested** — a third party signed the observed receipt. Future work;
   the schema has a slot for it, nothing implements it yet.

## Receipt schema v1 (JSON)

```jsonc
{
  "schema": 1,
  "package": {
    "name": "json",                  // a buzztail name, not a repo name
    "version": "0.1.0",
    "url": "https://…/json-0.1.0.zip",
    "revision": "abc123…"            // immutable: git sha or archive sha256
  },
  "tree_hash": "sha256:…",           // canonical content hash (length-framed
                                     // encoding, git metadata excluded)
  "specs": [
    { "path": "specs/tool-loop.antt", "hash": "sha256:…" }
  ],
  "checker": {
    "identity": "antt",              // the checker's name
    "version": "0.x.y",
    "binary_sha256": "sha256:…"      // WHICH binary ran, not just its name
  },
  "libraries": [
    { "name": "rattle", "revision": "…" }   // library revisions in scope
  ],
  "command": {
    "argv": ["antt", "check", "specs/tool-loop.antt"],
    "holes_allowed": false           // the honest flag: was `hole` accepted?
  },
  "results": [
    {
      "spec": "specs/tool-loop.antt",
      "exit_code": 0,
      "admitted": ["impl-Loop-complete"],  // declarations the checker accepted
      "rejected": [],
      "holes": []
    }
  ],
  "assumptions": [
    { "name": "str.address_space", "scope": "String facts in this package" }
  ],
  "checked_at": "2026-12-20T01:00:00Z"  // informational, NOT identity
}
```

### What must be hashed to bind the proof to the exact code and spec

The package-tree hash (already implemented in `rattle-pm`, length-framed
canonical encoding) plus a per-spec-file hash. The receipt is bound to the
**content**, not the path it was checked at: two clones at different roots
produce the same tree hash, so the receipt travels.

### What checker/toolchain data is essential for reproduction

Checker identity + version + binary sha256, the library revisions in scope,
and the exact argv including whether holes were allowed. With those, another
machine can rebuild the same checker (AnTT builds with cargo in minutes — the
multi-hour build is Rattle's, not AnTT's) and re-run the check.

### Which fields are registry-neutral

Everything above is plain JSON with no transport assumptions: rattlebell, a
git-tag workflow, or a folder can all consume the same receipt. Nothing names
a registry, a store layout, or a download mechanism. The buzztail crate's
`proof-status` is the renderer; the receipt is the data it renders.

### Missing, stale, mismatched evidence

- **Missing** — no receipt: `proof-status` shows `✗ unproved` (state 1 only).
- **Stale** — the tree hash in the receipt no longer matches the current tree:
  the receipt is marked `stale`, not deleted; the mismatch is visible.
- **Mismatched** — the receipt's spec hashes differ from the specs on disk:
  marked `mismatched`. A receipt never silently overwrites a disagreement.

## The injectivity companion (separate, small)

The hashing already uses length-framed encoding. The plan: reimplement the
encoder in Rattle and prove it injective — distinct canonical file-tree
encodings produce distinct pre-hash byte strings.

What that proves, exactly: **the encoder is injective**, so two distinct file
trees never produce the same pre-hash bytes. It does *not* prove SHA-256
collision-resistance (a hash function's collisions are a separate question),
and the headline must not overclaim it. "A package manager whose hash encoding
is machine-proved" is the honest version; "collision-resistant hash" is not.

## Trust boundary, stated plainly

The receipt binds: package content → spec content → checker binary → argv →
results. It does not bind the *world*: the timestamp is informational, the
signature slot is empty, and re-checking is always allowed. That is the
design: evidence, not trust.

## First contribution (this issue)

The schema and trust boundary above. Implementation follows in `rattle-pm`
(`check` writes receipts in this format; `proof-status` renders all three
states), then the injectivity proof in Rattle.