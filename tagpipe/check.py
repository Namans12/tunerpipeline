"""Stage 8 (§9): post-run verification checklist, scripted.

- exactly one banner per intended album (TALB/TPE2/TDRC/TCON uniform)
- byte-identical art per album (md5)
- no oversized embedded art
- filenames follow `$Artist - $Song_name - $Album.mp3` (from tags)
- exactly one USLT on vocal tracks
- post-run audit: tags cross-checked against ORIGINAL filename words (plan.csv)
"""
import os

from mutagen.id3 import ID3

from . import util
from .plan import read_plan
from .retag import target_name


def run(folder: str, **_) -> int:
    files = util.list_mp3s(folder)
    problems = []
    albums: dict[str, list] = {}
    for f in files:
        base = os.path.basename(f)
        try:
            tags = ID3(f)
        except Exception as e:
            problems.append(f"{base}: unreadable tags ({e})")
            continue
        text = lambda k: str(tags.get(k, "")) if tags.get(k) else ""
        alb = text("TALB")
        apics = tags.getall("APIC")
        row = {"file": base, "artist": text("TPE1"), "albumartist": text("TPE2"),
               "title": text("TIT2"), "year": text("TDRC") or text("TYER"),
               "genre": text("TCON"),
               "art_md5": util.md5(apics[0].data) if apics else "",
               "art_kb": sum(len(a.data) for a in apics) // 1024,
               "art_count": len(apics),
               "uslt": len([u for u in tags.getall("USLT") if str(u.text).strip()])}
        albums.setdefault(alb, []).append(row)

        # naming convention check (tags -> expected filename)
        expected = target_name({"artist": row["artist"], "title": row["title"],
                                "album": alb})
        if util.norm_key(base) != util.norm_key(expected):
            problems.append(f"{base}: name != convention (expected: {expected})")
        if row["art_count"] == 0:
            problems.append(f"{base}: no embedded art")
        elif row["art_count"] > 1:
            problems.append(f"{base}: {row['art_count']} APIC frames")
        if row["art_kb"] > 600:
            problems.append(f"{base}: embedded art {row['art_kb']} KB (oversized)")
        if row["uslt"] > 1:
            problems.append(f"{base}: {row['uslt']} USLT frames")
        for junk in util.JUNK_FRAMES:
            if tags.getall(junk):
                problems.append(f"{base}: junk frame {junk} present")

    print(f"Album banners: {len(albums)}")
    for alb, rows in sorted(albums.items()):
        arts = {r["art_md5"] for r in rows}
        for field in ("albumartist", "year", "genre"):
            vals = {r[field] for r in rows}
            if len(vals) > 1:
                problems.append(f"album '{alb}': non-uniform {field} {sorted(vals)}")
        if len(arts) > 1:
            problems.append(f"album '{alb}': {len(arts)} different art images")
        print(f"  [{len(rows):3}] {alb or '(no album)'}")

    # §9 cross-check: final tags vs ORIGINAL filenames recorded in plan.csv
    try:
        plan = {util.norm_key(target_name(r)): r for r in read_plan(folder)}
        for alb, rows in albums.items():
            for r in rows:
                orig = plan.get(util.norm_key(r["file"]))
                if orig is None:
                    continue
                # use basename only: a subfolder name (e.g. "Album 2019") would
                # otherwise pollute the token-overlap signal
                orig_stem = os.path.splitext(os.path.basename(orig["filename"]))[0]
                if len(util.tokens(orig_stem)) < 2:
                    continue  # uninformative original name (e.g. track1.mp3) — no signal
                overlap = util.token_overlap(
                    orig_stem, f"{r['artist']} {r['title']}")
                if overlap < 0.34:
                    problems.append(
                        f"{r['file']}: tags disagree with original filename "
                        f"'{orig['filename']}' — investigate (wrong-song risk)")
    except SystemExit:
        print("(no plan.csv — skipping original-filename cross-check)")

    if problems:
        print(f"\n{len(problems)} problem(s):")
        for p in problems:
            print(f"  ✗ {p}")
        return 1
    print("\nAll checks passed ✓")
    return 0
