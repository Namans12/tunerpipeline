"""tagpipe CLI — run stages of the retag/rename pipeline on a folder of MP3s.

Usage:
    python -m tagpipe <stage> --folder <path> [options]

Stages (in order):
    audit     scan files, report problem classes           (read-only)
    backup    copy all mp3s to a backup folder             (writes backup)
    verify    AcoustID fingerprint verification            (read-only; --quarantine moves failures)
    plan      build reviewable _pipeline/plan.csv          (read-only; network enrich unless --offline)
    art       fetch canonical album art per album          (writes _pipeline/art/)
    lyrics    fetch LRCLIB lyrics                          (writes _pipeline/lyrics/)
    retag     write tags + rename files                    (dry-run unless --apply)
    check     post-run verification checklist              (read-only)
    run       audit -> backup -> verify -> plan, then stops for plan.csv review
"""
import argparse
import sys

from . import audit, backup, verify, plan, art, lyrics, retag, check


def main(argv=None):
    p = argparse.ArgumentParser(prog="tagpipe", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("stage", choices=["audit", "backup", "verify", "plan", "art",
                                     "lyrics", "retag", "check", "run"])
    p.add_argument("--folder", required=True, help="folder of MP3s to process")
    p.add_argument("--backup", help="backup destination (default: <folder>_backup)")
    p.add_argument("--key", help="AcoustID application key (or env ACOUSTID_API_KEY)")
    p.add_argument("--quarantine", action="store_true",
                   help="verify: move MISMATCH/NOMATCH/ERROR files to _Unverified/")
    p.add_argument("--offline", action="store_true",
                   help="plan: skip network enrichment (tags/filename only)")
    p.add_argument("--apply", action="store_true",
                   help="retag: actually write tags and rename (default is dry-run)")
    p.add_argument("--force", action="store_true",
                   help="retag: allow --apply without a recorded backup")
    a = p.parse_args(argv)

    kw = dict(folder=a.folder, backup=a.backup, key=a.key,
              do_quarantine=a.quarantine, offline=a.offline,
              apply=a.apply, force=a.force)

    if a.stage == "run":
        for name, mod in [("audit", audit), ("backup", backup),
                          ("verify", verify), ("plan", plan)]:
            print(f"\n===== {name.upper()} =====")
            rc = mod.run(**kw)
            if rc != 0 and name != "verify":  # verify may fail on missing fpcalc; plan still works
                return rc
        print("\nPipeline paused. Review/edit _pipeline/plan.csv, then run:\n"
              f"  python -m tagpipe art    --folder \"{a.folder}\"\n"
              f"  python -m tagpipe lyrics --folder \"{a.folder}\"\n"
              f"  python -m tagpipe retag  --folder \"{a.folder}\"          # dry-run\n"
              f"  python -m tagpipe retag  --folder \"{a.folder}\" --apply\n"
              f"  python -m tagpipe check  --folder \"{a.folder}\"")
        return 0

    mod = {"audit": audit, "backup": backup, "verify": verify, "plan": plan,
           "art": art, "lyrics": lyrics, "retag": retag, "check": check}[a.stage]
    return mod.run(**kw)


if __name__ == "__main__":
    sys.exit(main())
