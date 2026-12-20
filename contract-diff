#!/usr/bin/env python3
# Copyright 2026 Zdgsd
# SPDX-License-Identifier: Apache-2.0
"""contract-diff — emit and check the semver refinement obligations (#90).

A conventional package manager diffs versions. This diffs *contracts*: for
each declaration both releases share, it generates the two AnTT proof
obligations a SemVer checker would need, checks them with `antt`, and reports
which hold.

  contract-diff OLD_DIR NEW_DIR [--antt antt] [--json] [--receipt PATH]

Each version folder holds an `antt-project.json` and a `Lib.antt` whose public
contract is declared as a pair of predicates, by convention:

  pub <name>_req : (x : A) → Type 0            -- the precondition (requires)
  pub <name>_ens : (x : A) → (r : B) → Type 0  -- the postcondition (ensures)

For each name shared by both releases the tool generates:

  O1  (x : A) → old_req x → new_req x            -- precondition refinement
  O2  (x : A) → (r : B) → old_req x → new_ens x r → old_ens x r
                                                 -- postcondition preservation

and checks them with `omega`. O1 proved means the new release accepts every
input the old one did. O2 proved means a caller relying on the old
postcondition still gets it. An unproved obligation is recorded with the
counterexample antt found, not hidden.

Exit 0 when every shared contract's obligations are proved and no contract is
lost; exit 1 otherwise. Declarations only in the new release are reported as
additions, never as breaks.

What v1 does NOT do, stated plainly: it reads only simple `(x : A)` binders
over `ℕ`; a domain it does not recognise makes that obligation `incomplete`,
not proved. It checks that the new contract *refines* the old, not that either
is meaningful: if both releases promise nothing (e.g. `zero ≤ r`), O2 passes
vacuously.

Implementation notes: the two versions are copied into one scratch project as
modules `ContractDiff.Old` / `ContractDiff.New`, and their contract predicates
are marked `abbrev pub` there so the obligation checker can unfold them (the
package's own files keep their `pub`). The receipt carries the sha256 of each
version's Lib.antt, so a receipt is bound to the contract text it judged.
"""

import argparse
import hashlib
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path


def die(msg):
    sys.exit("contract-diff: %s" % msg)


# --- parsing ---------------------------------------------------------------

REQUIRE_RE = re.compile(r"^pub\s+(?P<name>[A-Za-z_][\w-]*)\s*:\s*(?P<body>.+)$")


def parse_binders(segment):
    """Parse leading `(x : A)` binders off a type segment.

    Returns (list of (name, type), rest). Only simple `(name : Type)` binders
    are recognised; a binder AnTT could not parse makes the list shorter than
    expected, which the caller reads as `incomplete`.
    """
    binders, rest = [], segment.strip()
    while True:
        m = re.match(r"^\((?P<name>[A-Za-z_][\w-]*)\s*:\s*(?P<type>[^)]*)\)\s*", rest)
        if not m:
            break
        binders.append((m.group("name"), m.group("type").strip()))
        after = rest[m.end():]
        arrow = re.match(r"^→\s*", after)
        rest = after[arrow.end():] if arrow else ""
    return binders, rest


def contracts(lib_text):
    """Extract the contract predicates of one version's Lib.antt.

    Returns (contracts_map, other_public_names) where contracts_map is
    {name: {"req": type_body, "ens": type_body}} for every `<name>_req` /
    `<name>_ens` pair found (either side may be missing).
    """
    reqs, ens, others = {}, {}, []
    for line in lib_text.splitlines():
        stripped = line.strip()
        if not stripped.startswith("pub "):
            continue
        m = REQUIRE_RE.match(stripped)
        if not m:
            continue
        name, body = m.group("name"), m.group("body")
        if name.endswith("_req"):
            reqs[name[: -len("_req")]] = body
        elif name.endswith("_ens"):
            ens[name[: -len("_ens")]] = body
        else:
            others.append(name)
    out = {}
    for name in sorted(set(reqs) | set(ens)):
        out[name] = {"req": reqs.get(name), "ens": ens.get(name)}
    return out, others


# --- obligation generation -------------------------------------------------

# Domains v1 recognises in the obligations file. Everything else is
# `incomplete`, stated rather than guessed.
KNOWN_DOMAINS = {"ℕ"}


def obligation_for(name, old, new):
    """Build the obligations for one shared contract.

    Returns a list of (obligation_name, antt_text_or_None, note). antt_text is
    None when the obligation could not be generated (the note says why); the
    caller records such obligations as `incomplete`.
    """
    out = []

    # O1: precondition refinement.
    old_req, new_req = old.get("req"), new.get("req")
    if old_req and new_req:
        old_binders, _ = parse_binders(old_req)
        if not old_binders:
            out.append(("%s_o1" % name, None, "precondition binder not parseable"))
        else:
            x, a = old_binders[0]
            if a not in KNOWN_DOMAINS:
                out.append(("%s_o1" % name, None,
                            "domain %r not in v1's known domains" % a))
            else:
                out.append((
                    "%s_o1" % name,
                    "pub %s_o1 : (%s : %s) → %s_old_req %s → %s_new_req %s\n"
                    "%s_o1 %s h = omega" % (name, x, a, name, x, name, x, name, x),
                    None,
                ))
    elif old_req and not new_req:
        out.append(("%s_o1" % name, None,
                    "precondition dropped by the new release (trivially refined)"))
    elif new_req and not old_req:
        # The old release required nothing; the new one requires P(x), so every
        # input must satisfy P: the obligation is `new_req x` at arbitrary x.
        new_binders, _ = parse_binders(new_req)
        if new_binders and new_binders[0][1] in KNOWN_DOMAINS:
            x, a = new_binders[0]
            out.append((
                "%s_o1" % name,
                "pub %s_o1 : (%s : %s) → %s_new_req %s\n"
                "%s_o1 %s = omega" % (name, x, a, name, x, name, x),
                None,
            ))
        else:
            out.append(("%s_o1" % name, None, "precondition binder not parseable"))
    # else: neither has a precondition; nothing to refine.

    # O2: postcondition preservation. The old postcondition is what callers
    # relied on; the new one is what they now get. O2 asks: does the new
    # promise imply the old one, for every input the old contract accepted?
    old_ens, new_ens = old.get("ens"), new.get("ens")
    if old_ens and new_ens:
        old_binders, _ = parse_binders(old_ens)
        if len(old_binders) < 2:
            out.append(("%s_o2" % name, None, "postcondition binders not parseable"))
        else:
            (x, a), (r, b) = old_binders[0], old_binders[1]
            if a not in KNOWN_DOMAINS or b not in KNOWN_DOMAINS:
                out.append(("%s_o2" % name, None, "domain not in v1's known domains"))
            else:
                if old_req:
                    out.append((
                        "%s_o2" % name,
                        "pub %s_o2 : (%s : %s) → (%s : %s) → %s_old_req %s → "
                        "%s_new_ens %s %s → %s_old_ens %s %s\n"
                        "%s_o2 %s %s h1 h2 = omega"
                        % (name, x, a, r, b, name, x, name, x, r, name, x, r,
                           name, x, r),
                        None,
                    ))
                else:
                    # The old release required nothing: the new postcondition
                    # must hold at every input by itself.
                    out.append((
                        "%s_o2" % name,
                        "pub %s_o2 : (%s : %s) → (%s : %s) → "
                        "%s_new_ens %s %s → %s_old_ens %s %s\n"
                        "%s_o2 %s %s h1 = omega"
                        % (name, x, a, r, b, name, x, r, name, x, r, name, x, r),
                        None,
                    ))
    elif old_ens and not new_ens:
        out.append(("%s_o2" % name, None,
                    "postcondition dropped by the new release"))
    elif new_ens and not old_ens:
        out.append(("%s_o2" % name, None,
                    "postcondition added (old guaranteed nothing)"))
    return out


def contract_names(text):
    """The `*_req` / `*_ens` declaration names a Lib.antt actually declares."""
    return sorted({m.group(1) for m in
                   (REQUIRE_RE.match(l.strip()) for l in text.splitlines())
                   if m and (m.group(1).endswith("_req") or m.group(1).endswith("_ens"))})


def use_line(text, module, names, side):
    """One aliased `from ContractDiff.MODULE use …` line, or None.

    Each declaration is aliased `<base>_<side>_req` / `<base>_<side>_ens` so
    Old and New never collide and the obligation bodies can reference them
    unambiguously. `side` is "old" or "new".
    """
    picked = [n for n in names
              if re.search(r"^pub\s+%s\b" % re.escape(n), text, re.M)]
    if not picked:
        return None
    aliased = ", ".join(
        "%s as %s_%s_%s" % (n,
                            n[: -len("_req")] if n.endswith("_req") else n[: -len("_ens")],
                            side,
                            "req" if n.endswith("_req") else "ens")
        for n in picked)
    return "from ContractDiff.%s use %s" % (module, aliased)


def mark_abbrev(text):
    """Mark contract predicates `abbrev pub` so importers can unfold them."""
    out = []
    for line in text.splitlines():
        stripped = line.strip()
        if re.match(r"^pub\s+[A-Za-z_][\w-]*_(req|ens)\s*:", stripped):
            out.append(line.replace("pub ", "abbrev pub ", 1))
        else:
            out.append(line)
    return "\n".join(out) + "\n"


def build_obligation_project(old_text, new_text, obligations):
    """Write a scratch AnTT project that checks the generated obligations.

    Layout AnTT expects: antt-project.json beside src/, src/Lib.antt naming the
    submodules. Contract predicates are marked `abbrev pub` in the copies so
    the obligation module can unfold them. Returns (tmp_dir, pre_notes) where
    pre_notes is {obligation_name: note} for obligations that could not be
    generated.
    """
    tmp = Path(tempfile.mkdtemp(prefix="contract-diff-"))
    src = tmp / "src"
    src.mkdir()
    (tmp / "antt-project.json").write_text(json.dumps(
        {"name": "ContractDiff", "native-extensions": ["nat"]}, indent=2))

    (src / "Old.antt").write_text(mark_abbrev(old_text))
    (src / "New.antt").write_text(mark_abbrev(new_text))

    obl_lines = ["from Prim.Native.Nat use ℕ", ""]
    for line in (use_line(old_text, "Old", contract_names(old_text), "old"),
                 use_line(new_text, "New", contract_names(new_text), "new")):
        if line:
            obl_lines.append(line)
    obl_lines.append("")

    pre_notes = {}
    for item in obligations:
        oname, antt, note = item
        if antt is None:
            pre_notes[oname] = note or "not generated"
            continue
        obl_lines.append(antt)
        obl_lines.append("")
    (src / "Lib.antt").write_text("pub mod Old\npub mod New\npub mod Obligations\n")
    (src / "Obligations.antt").write_text("\n".join(obl_lines) + "\n")
    return tmp, pre_notes


# --- checking --------------------------------------------------------------

ERROR_KINDS = ("TacticRefused", "DependsOnUnadmitted", "Scope", "Parse",
               "TypeMismatch", "ResourceLimit", "Layout")


def tidy_detail(line):
    """Strip the scratch-dir path prefix from an antt error line."""
    m = re.search(r"((?:Old|New|Obligations)\.antt:\d+:\d+.*)$", line.strip())
    return m.group(1) if m else line.strip()


def classify(out, obligation_names, pre_notes):
    """Classify each obligation from antt's output.

    A declaration antt admitted produces no error line naming it; a refusal
    line says `in `NAME`: …`. Anything else is proved. Obligations that could
    not be generated are `incomplete`. If the obligations module stopped before
    the end of the file (an import error), the obligations after the halt were
    never checked and are reported unproved rather than silently passed.
    """
    # Safety net: if the project check produced no admitted-declaration summary
    # at all (e.g. a parse error in a generated file), nothing was proved.
    project_ok = "admitted" in out

    # Did the obligations module stop before checking every declaration?
    halted = None
    m = re.search(r"Obligations\.antt:\s*(\d+)\s*declaration\(s\)\s*admitted,\s*"
                  r"(\d+)\s*rejected,\s*(\d+)\s*with holes", out)
    if m:
        seen = sum(int(g) for g in m.groups())
        if seen < len(obligation_names):
            halted = "obligations module stopped before checking every obligation"

    verdicts = {}
    for oname in obligation_names:
        if oname in pre_notes:
            verdicts[oname] = ("incomplete", pre_notes[oname])
            continue
        if not project_ok:
            verdicts[oname] = ("unproved", "project check failed (see antt output)")
            continue
        refused = None
        for line in out.splitlines():
            if oname not in line:
                continue
            for kind in ERROR_KINDS:
                if kind in line:
                    refused = line.strip()
                    break
            if refused:
                break
        if refused:
            verdicts[oname] = ("unproved", tidy_detail(refused))
        elif halted:
            verdicts[oname] = ("unproved", halted)
        else:
            verdicts[oname] = ("proved", "")
    return verdicts


def check_obligations(tmp, antt):
    """Run `antt check --no-cache` over the generated project."""
    result = subprocess.run(
        [antt, "check", "--no-cache", str(tmp / "src")],
        capture_output=True, text=True, timeout=300)
    return result.returncode, result.stdout + result.stderr


# --- main ------------------------------------------------------------------

def main():
    ap = argparse.ArgumentParser(prog="contract-diff")
    ap.add_argument("old", help="the old version's folder (antt-project.json + Lib.antt)")
    ap.add_argument("new", help="the new version's folder (antt-project.json + Lib.antt)")
    ap.add_argument("--antt", default="antt", help="the antt executable")
    ap.add_argument("--json", action="store_true", help="emit the receipt as JSON")
    ap.add_argument("--receipt", metavar="PATH", help="write the receipt JSON to PATH")
    args = ap.parse_args()

    old_lib, new_lib = Path(args.old) / "Lib.antt", Path(args.new) / "Lib.antt"
    for folder, lib, label in ((args.old, old_lib, "old"), (args.new, new_lib, "new")):
        if not lib.exists():
            die("no Lib.antt in the %s folder (%s)" % (label, folder))

    old_text = old_lib.read_text()
    new_text = new_lib.read_text()
    old_contracts, old_others = contracts(old_text)
    new_contracts, new_others = contracts(new_text)

    shared = sorted(set(old_contracts) & set(new_contracts))
    lost = sorted(set(old_contracts) - set(new_contracts))
    added = sorted(set(new_contracts) - set(old_contracts))

    obligations = []
    for name in shared:
        obligations.extend(obligation_for(name, old_contracts[name], new_contracts[name]))

    tmp, pre_notes = build_obligation_project(old_text, new_text, obligations)
    returncode, out = check_obligations(tmp, args.antt)
    obligation_names = [o[0] for o in obligations]
    verdicts = classify(out, obligation_names, pre_notes)

    breaking = (any(v[0] != "proved" for v in verdicts.values()) or bool(lost))

    receipt = {
        "schema": 1,
        "kind": "contract-diff",
        "old": {"path": str(Path(args.old).resolve()),
                "lib_sha256": hashlib.sha256(old_text.encode()).hexdigest()},
        "new": {"path": str(Path(args.new).resolve()),
                "lib_sha256": hashlib.sha256(new_text.encode()).hexdigest()},
        "shared_contracts": shared,
        "lost_contracts": lost,
        "added_contracts": added,
        "obligations": {k: {"status": v[0], "detail": v[1]} for k, v in verdicts.items()},
        "verdict": "BREAKING" if breaking else "COMPATIBLE",
        "checker": {"identity": "antt", "argv": [args.antt, "check", "--no-cache"]},
    }

    if args.receipt:
        Path(args.receipt).write_text(json.dumps(receipt, indent=2) + "\n")
    if args.json:
        print(json.dumps(receipt, indent=2))

    if not args.json:
        print("Shared contracts: %s" % (", ".join(shared) if shared else "(none)"))
        if lost:
            print("Lost contracts:   %s  ← BREAKING" % ", ".join(lost))
        if added:
            print("Added contracts:  %s" % ", ".join(added))
        print()
        for oname, (status, detail) in verdicts.items():
            mark = {"proved": "✓", "unproved": "✗", "incomplete": "◌"}[status]
            line = "  %s %-18s %s" % (mark, oname, status)
            if detail and status != "proved":
                # Prefer antt's counterexample clause ("the goal fails, at …")
                # over the raw refusal text, which buries it.
                m = re.search(r"(the goal fails[^.]*)", detail)
                line += "  — %s" % (m.group(1).strip() if m else detail[:100])
            print(line)
        print()
        print("Upgrade verdict: %s" % ("BREAKING" if breaking else "COMPATIBLE"))

    sys.exit(1 if breaking else 0)


if __name__ == "__main__":
    main()
