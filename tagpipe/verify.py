"""Stage 3 (§2): fingerprint verification via AcoustID.

Key rules implemented:
- inspect the FULL candidate list, not just the top hit (polluted clusters);
- a top hit contradicting the filename is a TIE, not a verdict;
- cross-check candidates against the original filename tokens;
- quarantine only with --quarantine, and never on a tie.
"""
import csv
import os
import shutil

from . import util

try:
    import acoustid
    HAVE_ACOUSTID = True
except ImportError:
    HAVE_ACOUSTID = False


def fpcalc_available() -> bool:
    return shutil.which("fpcalc") is not None


def classify(path: str, candidates: list, folder: str) -> dict:
    """candidates: [(score, rid, title, artist), ...] from acoustid.match."""
    fname = os.path.splitext(os.path.basename(path))[0]  # basename only for token match
    row = {"filename": os.path.relpath(path, folder)}  # relpath: unique across subfolders
    if not candidates:
        row.update(verdict="NOMATCH", score="", match="", note="no fingerprint match")
        return row
    top = candidates[0]
    row["score"] = f"{top[0]:.2f}"
    row["match"] = f"{top[3]} - {top[2]}"
    # does ANY strong candidate agree with the filename? (§2 tie rule)
    agreeing = [c for c in candidates
                if c[0] >= 0.85 and c[2] and util.token_overlap(fname, f"{c[3]} {c[2]}") >= 0.5]
    top_agrees = top[2] and util.token_overlap(fname, f"{top[3]} {top[2]}") >= 0.5
    if top[0] >= 0.90 and top_agrees:
        row["verdict"] = "OK"
        row["note"] = ""
    elif top[0] >= 0.90 and agreeing:
        best = max(agreeing, key=lambda c: c[0])
        row["verdict"] = "TIE"
        row["match"] = f"{best[3]} - {best[2]}"
        row["score"] = f"{best[0]:.2f}"
        row["note"] = (f"cluster also says '{top[3]} - {top[2]}' ({top[0]:.2f}) — "
                       "verify by duration/listen (§10/§12)")
    elif top[0] >= 0.90:
        row["verdict"] = "MISMATCH"
        row["note"] = "no candidate matches the filename — possible impostor"
    else:
        row["verdict"] = "WEAK"
        row["note"] = "score < 0.90 — live/edit/obscure? verify manually (§10)"
    return row


def run(folder: str, key: str | None = None, do_quarantine: bool = False, **_) -> int:
    cfg = util.load_config(folder, key)
    if not HAVE_ACOUSTID:
        print("pyacoustid not installed (pip install pyacoustid) — cannot verify.")
        return 1
    if not fpcalc_available():
        print("fpcalc (Chromaprint) not on PATH — cannot fingerprint. "
              "Install from https://acoustid.org/chromaprint")
        return 1
    if not cfg.get("acoustid_key"):
        print("No AcoustID application key. Pass --key, set ACOUSTID_API_KEY, "
              "or put {'acoustid_key': ...} in _pipeline/config.json")
        return 1

    rows = []
    for f in util.list_mp3s(folder):
        try:
            cands = [c for c in acoustid.match(cfg["acoustid_key"], f)]
            row = classify(f, cands, folder)
        except Exception as e:
            row = {"filename": os.path.relpath(f, folder), "verdict": "ERROR",
                   "score": "", "match": "", "note": str(e)}
        rows.append(row)
        print(f"  {row['verdict']:8} {row['score']:>5} {row['filename']}"
              + (f"  -> {row['match']}" if row["match"] else "")
              + (f"  [{row['note']}]" if row["note"] else ""))

    out = os.path.join(util.pipe_dir(folder), "verify.csv")
    with open(out, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=["filename", "verdict", "score", "match", "note"])
        w.writeheader()
        w.writerows(rows)
    counts = {}
    for r in rows:
        counts[r["verdict"]] = counts.get(r["verdict"], 0) + 1
    print(f"\n{out}\nSummary: " + ", ".join(f"{k}={v}" for k, v in sorted(counts.items())))

    if do_quarantine:
        for r in rows:
            if r["verdict"] in ("MISMATCH", "NOMATCH", "ERROR"):
                path = os.path.join(folder, r["filename"])
                if os.path.exists(path):
                    util.quarantine(folder, path,
                                    f"{r['verdict']}: {r['note'] or r['match']}")
    elif any(r["verdict"] in ("MISMATCH", "NOMATCH", "ERROR") for r in rows):
        print("Re-run with --quarantine to move MISMATCH/NOMATCH/ERROR files to _Unverified\\ "
              "(TIE and WEAK are never auto-quarantined — resolve those by hand, §10/§12).")
    return 0
