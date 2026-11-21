"""Stage 6 (§6): USLT lyrics from LRCLIB with cleaned-query retries.

Lyrics are cached to _pipeline/lyrics/<filename>.txt ; retag embeds them.
Policy: mixes/instrumentals/mashups get none (row note marks candidates).
"""
import os
import re

from mutagen.mp3 import MP3

from . import util
from .plan import read_plan


def lyr_dir(folder: str) -> str:
    d = os.path.join(util.pipe_dir(folder), "lyrics")
    os.makedirs(d, exist_ok=True)
    return d


def lyric_path(folder: str, filename: str) -> str:
    # filename may be a subfolder-relative path (e.g. "Album/Track.mp3") — flatten
    # it into a single cache filename so we never need to mkdir nested cache dirs.
    stem = os.path.splitext(filename)[0].replace(os.sep, "__").replace("/", "__")
    return os.path.join(lyr_dir(folder), stem + ".txt")


def variants(artist: str, title: str):
    """Cleaned query variants (§6.4): strip feat/remix brackets, split artists."""
    yield artist, title
    t = re.sub(r"\s*[\(\[][^)\]]*[\)\]]", "", title).strip()
    if t and t != title:
        yield artist, t
    for sep in ("&", ",", " x ", " feat. ", " ft. "):
        if sep in artist:
            yield artist.split(sep)[0].strip(), t or title
            break


def run(folder: str, **_) -> int:
    import concurrent.futures
    import threading

    rows = read_plan(folder)
    got = skipped = missing = 0
    print_lock = threading.Lock()

    def process_row(r):
        nonlocal got, skipped, missing
        fname, title, artist = r["filename"], r["title"], r["artist"]
        if util.NO_LYRICS_RE.search(title):
            with print_lock:
                skipped += 1
                print(f"  policy-skip  {fname}")
            return

        genre_lower = r.get("genre", "").lower()
        if genre_lower in ("classical", "score"):
            with print_lock:
                skipped += 1
                print(f"  genre-skip   {fname}")
            return

        lp = lyric_path(folder, fname)
        if os.path.exists(lp):
            with print_lock:
                got += 1
            return

        path = os.path.join(folder, fname)
        try:
            duration = int(MP3(path).info.length)
        except Exception:
            duration = None

        found = None
        for a, t in variants(artist, title):
            res = util.lrclib_get(a, t, r.get("album") or None, duration) \
                or util.lrclib_get(a, t)
            if res and (res.get("plainLyrics") or "").strip():
                found = res
                break

        if found:
            with open(lp, "w", encoding="utf-8") as fh:
                fh.write(found["plainLyrics"].strip())
            if (found.get("syncedLyrics") or "").strip():
                with open(lp[:-4] + ".lrc", "w", encoding="utf-8") as fh:
                    fh.write(found["syncedLyrics"].strip())
            with print_lock:
                got += 1
                print(f"  fetched      {fname}")
        else:
            with print_lock:
                missing += 1
                print(f"  not-found    {fname}")

    print("Fetching lyrics concurrently using 16 workers...")
    with concurrent.futures.ThreadPoolExecutor(max_workers=16) as executor:
        list(executor.map(process_row, rows))

    print(f"\nLyrics: {got} available, {skipped} policy-skipped, {missing} not on LRCLIB "
          f"(existing USLT frames are kept at retag when no fetched file exists)")
    return 0
