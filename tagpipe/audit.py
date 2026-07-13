"""Stage 1 (§1): audit every file — bitrate, duration, frames, art, junk, corruption."""
import csv
import os

from mutagen.mp3 import MP3
from mutagen.id3 import ID3, ID3NoHeaderError

from . import util


def probe_container(path: str) -> str:
    """Detect video files hiding under .mp3 (§13) by magic bytes."""
    with open(path, "rb") as fh:
        head = fh.read(16)
    if head[4:8] == b"ftyp":
        return "mp4/mov container"
    if head[:4] == b"\x1aE\xdf\xa3":
        return "matroska/webm container"
    if head[:4] == b"RIFF":
        return "riff/avi-wav container"
    return ""


def audit_file(path: str, folder: str) -> dict:
    row = {"filename": os.path.relpath(path, folder),  # preserves subfolder identity
           "size_mb": round(os.path.getsize(path) / 1e6, 2)}
    row["container"] = probe_container(path)
    try:
        mp3 = MP3(path)
        row["duration_s"] = round(mp3.info.length, 1)
        row["bitrate_kbps"] = round(mp3.info.bitrate / 1000)
    except Exception as e:
        row["error"] = f"unreadable audio: {e}"
        if row["container"]:
            row["error"] += f" — {row['container']} hiding under .mp3 (§13: " \
                            "extract audio with ffmpeg or quarantine)"
        return row
    try:
        tags = ID3(path)
    except ID3NoHeaderError:
        row["error"] = "no ID3 tags"
        return row
    text = lambda k: str(tags.get(k, "")) if tags.get(k) else ""
    row.update(title=text("TIT2"), artist=text("TPE1"), albumartist=text("TPE2"),
               album=text("TALB"), track=text("TRCK"), year=text("TDRC") or text("TYER"),
               genre=text("TCON"))
    apics = tags.getall("APIC")
    row["art_count"] = len(apics)
    row["art_kb"] = round(sum(len(a.data) for a in apics) / 1024) if apics else 0
    row["art_md5"] = util.md5(apics[0].data) if apics else ""
    row["uslt_count"] = len([u for u in tags.getall("USLT") if str(u.text).strip()])
    row["junk_frames"] = ";".join(sorted({k.split(":")[0] for k in tags.keys()
                                          if k.split(":")[0] in util.JUNK_FRAMES}))
    # junk baked into text fields (§4)
    flags = []
    for field in ("title", "artist", "album"):
        if util.URL_JUNK_RE.search(row.get(field, "")):
            flags.append(f"url-junk in {field}")
    if row["art_kb"] > 1024:
        flags.append("oversized art")
    if not row["album"]:
        flags.append("no album")
    if not row["year"]:
        flags.append("no year")
    if row["container"]:
        flags.append("fake mp3 (video container)")
    row["flags"] = "; ".join(flags)
    return row


def run(folder: str, **_) -> int:
    files = util.list_mp3s(folder)
    if not files:
        print(f"No .mp3 files in {folder}")
        return 1
    rows = [audit_file(f, folder) for f in files]
    out = os.path.join(util.pipe_dir(folder), "audit.csv")
    cols = ["filename", "size_mb", "duration_s", "bitrate_kbps", "title", "artist",
            "albumartist", "album", "track", "year", "genre", "art_count", "art_kb",
            "art_md5", "uslt_count", "junk_frames", "container", "flags", "error"]
    with open(out, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)

    # summary
    albums = {}
    for r in rows:
        albums.setdefault(r.get("album", ""), []).append(r)
    print(f"Audited {len(rows)} files -> {out}")
    print(f"Album banners currently: {len(albums)}")
    for alb, rs in sorted(albums.items()):
        arts = {r.get("art_md5") or "" for r in rs}
        years = {r.get("year") or "" for r in rs}
        note = []
        if len(arts) > 1:
            note.append(f"{len(arts)} different art images")
        if len(years) > 1:
            note.append(f"years {sorted(years)}")
        print(f"  [{len(rs):3}] {alb or '(no album)'}"
              + (f"  ⚠ {', '.join(note)}" if note else ""))
    problems = [r for r in rows if r.get("flags") or r.get("error")]
    if problems:
        print(f"\n{len(problems)} file(s) flagged:")
        for r in problems:
            print(f"  {r['filename']}: {r.get('error') or r['flags']}")
    return 0
