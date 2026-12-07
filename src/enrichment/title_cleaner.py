from __future__ import annotations

import re
from dataclasses import dataclass, field


NOISE_BRACKETS_RE = re.compile(
    r"[\(\[\{][^)\]\}]*?(?:"
    r"official\s*(?:music\s*)?(?:video|mv|audio|lyric[s]?|visualizer)|"
    r"m/v|mv|lyrics?\s*(?:video)?|visualizer|audio|original|4k|hd|hq|"
    r"vietsub|engsub|sub\s*español|karaoke|prod\.?\s*by[^)\]\}]*"
    r")[^)\]\}]*?[\)\]\}]",
    re.IGNORECASE,
)

TRAILING_NOISE_RE = re.compile(
    r"\s*(?:\||-|/)\s*(?:"
    r"official\s*(?:music\s*)?(?:video|mv|audio|lyrics?\s*video|visualizer)|"
    r"m/v|mv|lyrics?\s*video|visualizer|official"
    r")\s*$",
    re.IGNORECASE,
)

FEAT_RE = re.compile(
    r"[\(\[]?\b(?:feat\.?|ft\.?|featuring)\s+([^)\]\-|/]+)[\)\]]?",
    re.IGNORECASE,
)

CHANNEL_SUFFIX_RE = re.compile(
    r"\s*(?:-\s*topic|official(?:\s*channel|\s*youtube)?|vevo|music)\s*$",
    re.IGNORECASE,
)

VARIANT_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("lofi_mix", re.compile(r"\b(?:lofi|lo-fi|chill\s*mix|study\s*beats|playlist|radio)\b", re.I)),
    ("live", re.compile(r"\b(?:live(?:\s*session|\s*acoustic|\s*performance)?|in\s*the\s*moonlight)\b", re.I)),
    ("cover", re.compile(r"\b(?:cover|mashup)\b", re.I)),
    ("remix", re.compile(r"\b(?:remix|bootleg|sped\s*up|slowed)\b", re.I)),
    ("ost", re.compile(r"\b(?:ost|soundtrack|nhạc\s*phim)\b", re.I)),
]


@dataclass
class ParsedMusicTitle:
    clean_song_title: str
    artist_name: str
    featured_artists: list[str] = field(default_factory=list)
    content_variant: str = "original"


def clean_channel_to_artist(channel_title: str) -> str:
    cleaned = CHANNEL_SUFFIX_RE.sub("", channel_title.strip()).strip()
    return cleaned or "Unknown Artist"


def detect_content_variant(raw_title: str) -> str:
    for variant_name, pattern in VARIANT_PATTERNS:
        if pattern.search(raw_title):
            return variant_name
    return "original"


def _normalize_for_match(text: str) -> str:
    return re.sub(r"[^a-z0-9à-ỹ]+", "", text.lower())


def parse_youtube_music_title(raw_title: str, channel_title: str = "") -> ParsedMusicTitle:
    """Smart parser for Vietnamese & International regular YouTube music titles.

    Handles both 'Artist - Song', 'Song - Artist', 'Artist | Song | Official MV',
    and single-segment titles using channel_title disambiguation.
    """
    variant = detect_content_variant(raw_title)
    working = raw_title.strip()

    # Extract featured artists before stripping brackets
    featured: list[str] = []
    for match in FEAT_RE.finditer(working):
        raw_feat = match.group(1).strip()
        for part in re.split(r"\s*(?:,|&|\bx\b)\s*", raw_feat):
            p = part.strip()
            if p and p not in featured:
                featured.append(p)
    working = FEAT_RE.sub("", working)

    # Remove [Official MV], (Lyrics Video), etc.
    working = NOISE_BRACKETS_RE.sub("", working)
    working = TRAILING_NOISE_RE.sub("", working)
    working = re.sub(r"\s{2,}", " ", working).strip(" -|–—")

    channel_artist = clean_channel_to_artist(channel_title)
    norm_channel = _normalize_for_match(channel_artist)

    # Split by pipe '|' or dash ' - ' / ' – '
    segments: list[str] = []
    if "|" in working:
        segments = [s.strip() for s in working.split("|") if s.strip()]
        # Remove trailing noise segment like "OFFICIAL MUSIC VIDEO"
        segments = [
            s for s in segments
            if not re.fullmatch(
                r"(?:official\s*(?:music\s*)?(?:video|mv|audio|lyrics?\s*video|visualizer)|mv|m/v)",
                s.strip(),
                flags=re.I,
            )
        ]
    elif re.search(r"\s+[-–—]\s+", working):
        segments = [s.strip() for s in re.split(r"\s+[-–—]\s+", working, maxsplit=1) if s.strip()]

    if len(segments) >= 2:
        left, right = segments[0], segments[1]
        norm_left = _normalize_for_match(left)
        norm_right = _normalize_for_match(right)

        # Disambiguate 'Song - Artist' vs 'Artist - Song' via YouTube channel name
        if norm_channel and len(norm_channel) >= 2:
            right_matches_channel = norm_right in norm_channel or norm_channel in norm_right
            left_matches_channel = norm_left in norm_channel or norm_channel in norm_left
            if right_matches_channel and not left_matches_channel:
                artist, song = right, left
            else:
                artist, song = left, right
        else:
            artist, song = left, right
    else:
        song = working if working else raw_title.strip()
        artist = channel_artist

    # Normalize ALL-CAPS titles (e.g. "SƠN TÙNG M-TP", "CHÚNG TA CỦA TƯƠNG LAI") gently
    if song.isupper() and len(song) > 5:
        song = song.title()
    if artist.isupper() and len(artist) > 5 and "M-TP" not in artist and "MCK" not in artist:
        artist = artist.title()

    return ParsedMusicTitle(
        clean_song_title=song.strip(" -|\"'"),
        artist_name=artist.strip(" -|\"'") or channel_artist,
        featured_artists=featured,
        content_variant=variant,
    )
