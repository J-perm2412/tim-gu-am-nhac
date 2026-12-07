from __future__ import annotations

import re
import httpx

TOPIC_TO_GENRE_MAP = {
    "Pop music": "Pop",
    "Indie rock": "Indie Rock",
    "Independent music": "Indie",
    "Hip hop music": "Hip-Hop / Rap",
    "Rhythm and blues": "R&B",
    "Soul music": "Soul / R&B",
    "Electronic music": "Electronic / EDM",
    "Electronic dance music": "EDM",
    "Rock music": "Rock",
    "Alternative rock": "Alternative Rock",
    "Jazz": "Jazz",
    "Classical music": "Classical",
    "Country music": "Country",
    "Acoustic music": "Acoustic",
    "Ballad": "Ballad",
    "Lo-fi music": "Lofi",
}

VIETNAMESE_DIACRITICS_RE = re.compile(
    r"[àáạảãâầấậẩẫăằắặẳẵèéẹẻẽêềếệểễìíịỉĩòóọỏõôồốộổỗơờớợởỡùúụủũưừứựửữỳýỵỷỹđ]",
    re.IGNORECASE,
)

MOOD_KEYWORDS = {
    "chill": ["chill", "lofi", "lo-fi", "relax", "study", "coffee"],
    "melancholic": ["buồn", "sad", "khóc", "cô đơn", "chia tay", "lần cuối", "ký ức", "limbo", "glimpse"],
    "acoustic": ["acoustic", "guitar", "piano", "unplugged", "live session"],
    "energetic": ["remix", "edm", "dance", "club", "upbeat", "party"],
    "nostalgic": ["80s", "90s", "city pop", "retro", "xưa", "hoài niệm"],
}

GENRE_KEYWORD_RULES: list[tuple[str, re.Pattern[str]]] = [
    ("Lofi Hip-Hop", re.compile(r"\b(?:lofi|lo-fi|chillhop|study\s*beats)\b", re.I)),
    ("City Pop", re.compile(r"\b(?:city\s*pop)\b", re.I)),
    ("Indie Việt", re.compile(r"\b(?:vũ\.|ngọt|chillies|cá\s*hồi\s*hoang|thịnh\s*suy|trang|madihu)\b", re.I)),
    ("R&B / Hip-Hop", re.compile(r"\b(?:r&b|rnb|mck|tlinh|wxrdie|low\s*g|keshi|joji)\b", re.I)),
    ("Rap / Hip-Hop", re.compile(r"\b(?:rap|hip\s*hop|đen\s*vâu|hieuthuhai|bray|karik|binz)\b", re.I)),
    ("Acoustic Ballad", re.compile(r"\b(?:acoustic|ballad|hà\s*anh\s*tuấn|see\s*sing\s*share)\b", re.I)),
    ("EDM / Remix", re.compile(r"\b(?:edm|remix|vinahouse|house|techno|trance)\b", re.I)),
    ("Rock / Alternative", re.compile(r"\b(?:rock|metal|punk|bức\s*tường)\b", re.I)),
    ("K-Pop / K-Indie", re.compile(r"\b(?:k-pop|kpop|bts|blackpink|newjeans|wave\s*to\s*earth|iu)\b", re.I)),
]


def fetch_lastfm_tags(
    artist: str,
    track: str,
    api_key: str,
    timeout: float = 8.0,
) -> list[str]:
    """Query Last.fm track.getTopTags (falling back to artist.getTopTags) for fine-grained genres."""
    if not api_key or not artist:
        return []

    url = "https://ws.audioscrobbler.com/2.0/"
    collected: list[str] = []

    try:
        with httpx.Client(timeout=timeout) as client:
            if track:
                resp = client.get(
                    url,
                    params={
                        "method": "track.gettoptags",
                        "artist": artist,
                        "track": track,
                        "api_key": api_key,
                        "format": "json",
                        "autocorrect": 1,
                    },
                )
                if resp.status_code == 200:
                    tags = resp.json().get("toptags", {}).get("tag", [])
                    if isinstance(tags, list):
                        collected.extend(
                            t["name"].strip()
                            for t in tags[:6]
                            if int(t.get("count", 0)) >= 10 and len(t.get("name", "")) <= 28
                        )

            if not collected:
                resp = client.get(
                    url,
                    params={
                        "method": "artist.gettoptags",
                        "artist": artist,
                        "api_key": api_key,
                        "format": "json",
                        "autocorrect": 1,
                    },
                )
                if resp.status_code == 200:
                    tags = resp.json().get("toptags", {}).get("tag", [])
                    if isinstance(tags, list):
                        collected.extend(
                            t["name"].strip()
                            for t in tags[:5]
                            if int(t.get("count", 0)) >= 15 and len(t.get("name", "")) <= 28
                        )
    except httpx.HTTPError:
        return []

    # Clean noisy Last.fm user tags like "seen live" or "favorites"
    banned = {"seen live", "favorites", "favourite", "awesome", "love", "my favorite"}
    return [t.title() for t in collected if t.lower() not in banned]


def infer_language_region(text: str, genres: list[str]) -> str:
    if any("lofi" in g.lower() or "instrumental" in g.lower() for g in genres):
        return "Instrumental"
    if VIETNAMESE_DIACRITICS_RE.search(text):
        return "Vietnamese"
    if re.search(r"[\u3040-\u30ff]", text) or any("city pop" in g.lower() or "j-pop" in g.lower() for g in genres):
        return "Japanese"
    if re.search(r"[\uac00-\ud7af]", text) or any("k-pop" in g.lower() or "k-indie" in g.lower() for g in genres):
        return "Korean"
    return "US-UK / International"


def infer_genres_and_moods(
    raw_title: str,
    artist_name: str,
    clean_song_title: str,
    youtube_topics: list[str],
    youtube_tags: list[str],
    lastfm_api_key: str = "",
) -> tuple[str, list[str], list[str], str]:
    """Combine Last.fm tags, YouTube Wikipedia topics, and domain heuristics."""
    combined_text = f"{artist_name} {clean_song_title} {raw_title} {' '.join(youtube_tags)}"
    genres: list[str] = []

    # 1. Last.fm enrichment if API key exists
    lastfm_tags = fetch_lastfm_tags(artist_name, clean_song_title, lastfm_api_key)
    for tag in lastfm_tags:
        if tag not in genres:
            genres.append(tag)

    # 2. YouTube Wikipedia topicCategories
    for topic in youtube_topics:
        mapped = TOPIC_TO_GENRE_MAP.get(topic)
        if mapped and mapped not in genres:
            genres.append(mapped)

    # 3. Domain keyword & artist rules
    for genre_label, pattern in GENRE_KEYWORD_RULES:
        if pattern.search(combined_text) and genre_label not in genres:
            genres.append(genre_label)

    # 4. Vietnamese Pop fallback if Vietnamese language detected without sub-genre
    lang_region = infer_language_region(f"{artist_name} {raw_title}", genres)
    if not genres:
        genres.append("V-Pop" if lang_region == "Vietnamese" else "Pop")
    elif lang_region == "Vietnamese" and "Pop" in genres and "V-Pop" not in genres:
        genres = ["V-Pop" if g == "Pop" else g for g in genres]

    # Mood tags
    moods: list[str] = []
    lower_blob = combined_text.lower()
    for mood, keywords in MOOD_KEYWORDS.items():
        if any(kw in lower_blob for kw in keywords):
            moods.append(mood)
    if not moods:
        moods.append("chill" if "Ballad" in genres[0] or "Indie" in genres[0] else "mainstream")

    primary_genre = genres[0]
    return primary_genre, genres[:4], moods[:4], lang_region
