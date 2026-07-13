"""Shared helpers: config, sanitizing, HTTP clients (iTunes / MusicBrainz / CAA / LRCLIB)."""
import os
import re
import json
import time
import shutil
import hashlib
import unicodedata
import datetime

import requests

PIPE_DIR = "_pipeline"
QUARANTINE_DIR = "_Unverified"
ILLEGAL = '<>:"/\\|?*'
JUNK_FRAMES = ("COMM", "TXXX", "PRIV", "POPM", "WXXX")
COUNTERFEIT_RE = re.compile(
    r"originally performed|karaoke|tribute|made famous by|greatest hits vol",
    re.I,
)
URL_JUNK_RE = re.compile(r"(?:www\.)?[a-z0-9-]+\.(?:com|net|org|in|info|cc)\S*", re.I)

UA = {"User-Agent": f"tagpipe/0.1 (local music library tool)"}


# ---------------------------------------------------------------- paths / io
def pipe_dir(folder: str) -> str:
    d = os.path.join(folder, PIPE_DIR)
    os.makedirs(d, exist_ok=True)
    return d


SKIP_DIRS = {PIPE_DIR, QUARANTINE_DIR}


def list_mp3s(folder: str):
    """Recursively find every .mp3 under folder (main dir + all subfolders),
    skipping the pipeline's own working dirs (_pipeline, _Unverified)."""
    out = []
    for root, dirs, files in os.walk(folder):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        for f in files:
            if f.lower().endswith(".mp3"):
                out.append(os.path.join(root, f))
    return sorted(out)


def quarantine(folder: str, path: str, reason: str) -> str:
    qdir = os.path.join(folder, QUARANTINE_DIR)
    os.makedirs(qdir, exist_ok=True)
    dest = os.path.join(qdir, os.path.basename(path))
    shutil.move(path, dest)
    with open(os.path.join(qdir, "REASONS.txt"), "a", encoding="utf-8") as log:
        log.write(f"{datetime.date.today()} | {os.path.basename(path)} | {reason}\n")
    print(f"  QUARANTINED -> {os.path.basename(path)}  ({reason})")
    return dest


def md5(data: bytes) -> str:
    return hashlib.md5(data).hexdigest()


# ------------------------------------------------------------- names / text
def sanitize(name: str) -> str:
    for ch in ILLEGAL:
        name = name.replace(ch, "")
    return name.strip()


def straighten(text: str) -> str:
    """Straight apostrophes/quotes per the naming rules."""
    return (
        text.replace("\u2019", "'")
        .replace("\u2018", "'")
        .replace("\u201c", '"')
        .replace("\u201d", '"')
    )


def norm_key(name: str) -> str:
    """Collision key: Unicode-NFC + casefold (accents must not fake duplicates)."""
    return unicodedata.normalize("NFC", name).casefold()


_STOPWORDS = {"the", "a", "an", "of", "in", "feat", "ft", "mp3", "official",
              "video", "audio", "lyrics", "hd", "hq", "and", "&", "-", "vs"}


def tokens(text: str) -> set:
    text = straighten(text or "").lower()
    text = re.sub(r"[^a-z0-9\s]", " ", text)
    return {t for t in text.split() if t and t not in _STOPWORDS}


def token_overlap(a: str, b: str) -> float:
    ta, tb = tokens(a), tokens(b)
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / min(len(ta), len(tb))


def strip_url_junk(text: str) -> str:
    return re.sub(r"\s{2,}", " ", URL_JUNK_RE.sub("", text or "")).strip(" -_")


VERSION_HINT_RE = re.compile(
    r"\b(remix|mix|edit|live|acoustic|sped.?up|slowed|mashup|bootleg|version|"
    r"instrumental|unplugged|reprise|dub|extended)\b", re.I)
NO_LYRICS_RE = re.compile(r"\b(instrumental|theme|mashup|bootleg|dj mix|megamix|"
                          r"aftermovie|intro|interlude)\b", re.I)


# ------------------------------------------------------------------ config
def load_config(folder: str, cli_key: str | None = None) -> dict:
    """Config precedence: CLI flag > env > <folder>/_pipeline/config.json."""
    cfg = {}
    cfg_path = os.path.join(folder, PIPE_DIR, "config.json")
    if os.path.exists(cfg_path):
        with open(cfg_path, encoding="utf-8") as fh:
            cfg = json.load(fh)
    key = cli_key or os.environ.get("ACOUSTID_API_KEY") or cfg.get("acoustid_key")
    cfg["acoustid_key"] = key
    return cfg


# --------------------------------------------------------------- HTTP APIs
class Http:
    """Small wrapper: retries, per-host politeness delay, iTunes 403 detection."""

    def __init__(self):
        self.s = requests.Session()
        self.s.headers.update(UA)
        self._last: dict[str, float] = {}
        self.itunes_blocked = False

    def get(self, url, params=None, min_gap=0.0, timeout=20):
        host = url.split("/")[2]
        wait = self._last.get(host, 0) + min_gap - time.time()
        if wait > 0:
            time.sleep(wait)
        try:
            r = self.s.get(url, params=params, timeout=timeout)
        finally:
            self._last[host] = time.time()
        return r


HTTP = Http()


def itunes(endpoint: str, params: dict, country: str = "us"):
    """iTunes search/lookup with rate-limit awareness (playbook §15.6)."""
    if HTTP.itunes_blocked:
        return None
    p = dict(params)
    p["country"] = country
    try:
        r = HTTP.get(f"https://itunes.apple.com/{endpoint}", p, min_gap=3.0)
    except requests.RequestException:
        return None
    if r.status_code == 403 or not r.text.strip():
        HTTP.itunes_blocked = True
        print("  !! iTunes API rate-limited (403/empty) — falling back to MusicBrainz")
        return None
    try:
        return r.json().get("results", [])
    except ValueError:
        return None


def itunes_multi_country(endpoint: str, params: dict, countries=("us", "in", "gb", "jp")):
    for c in countries:
        res = itunes(endpoint, params, country=c)
        if res:
            return res
        if HTTP.itunes_blocked:
            break
    return []


def is_counterfeit(album_name: str) -> bool:
    return bool(COUNTERFEIT_RE.search(album_name or ""))


def musicbrainz(path: str, params: dict):
    """MusicBrainz WS with mandatory 1 req/s politeness."""
    p = dict(params)
    p["fmt"] = "json"
    try:
        r = HTTP.get(f"https://musicbrainz.org/ws/2/{path}", p, min_gap=1.1)
        if r.ok:
            return r.json()
    except requests.RequestException:
        pass
    return None


def caa_front(release_group_mbid: str) -> bytes | None:
    """Cover Art Archive front-1200 for a release group (playbook §5.3)."""
    url = f"https://coverartarchive.org/release-group/{release_group_mbid}/front-1200"
    try:
        r = HTTP.get(url, min_gap=1.0, timeout=40)
        if r.ok and r.content[:3] in (b"\xff\xd8\xff", b"\x89PN"):
            return r.content
    except requests.RequestException:
        pass
    return None


def lrclib_get(artist: str, track: str, album: str | None = None,
               duration: int | None = None):
    params = {"artist_name": artist, "track_name": track}
    if album:
        params["album_name"] = album
    if duration:
        params["duration"] = duration
    try:
        r = HTTP.get("https://lrclib.net/api/get", params, min_gap=0.6)
        if r.ok:
            return r.json()
    except requests.RequestException:
        pass
    return None
