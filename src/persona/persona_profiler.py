from __future__ import annotations

import json
from typing import Any
import duckdb
import httpx

from src.config import Settings, get_settings
from src.persona.metrics_calculator import compute_persona_metrics
from src.schemas.models import PersonaProfileResult

TIME_BUCKET_LABELS_VI = {
    "late_night": "Đêm khuya (23h - 05h)",
    "morning": "Buổi sáng (05h - 12h)",
    "afternoon": "Buổi chiều (12h - 18h)",
    "evening": "Buổi tối (18h - 23h)",
}


def build_rule_based_persona(metrics: dict[str, Any]) -> tuple[str, str, str, list[str], str]:
    """Deterministic statistical & rule-based music persona classifier (100% free & offline)."""
    late_night = float(metrics["late_night_pct"])
    indie_pct = float(metrics["indie_affinity_pct"])
    repeat_score = float(metrics["repeat_loyalty_score"])
    diversity = float(metrics["genre_diversity_score"])
    vn_share = float(metrics["vietnamese_share_pct"])

    top_genre = metrics["top_genres"][0]["genre"] if metrics["top_genres"] else "V-Pop"
    default_song = {"title": "N/A", "artist": "N/A", "plays": 0, "youtube_url": "https://www.youtube.com"}
    most_song = metrics.get("most_played_song") or (metrics["top_songs"][0] if metrics.get("top_songs") else default_song)
    least_song = metrics.get("least_played_song") or (metrics["least_played_songs"][0] if metrics.get("least_played_songs") else default_song)
    top_artist = metrics["top_artists"][0]["artist"] if metrics["top_artists"] else "N/A"
    moods_str = ", ".join(metrics["top_moods"][:3]) or "chill"

    # Archetype Classification Tree
    if late_night >= 30.0 and (indie_pct >= 35.0 or "melancholic" in metrics["top_moods"]):
        code = "MIDNIGHT_INDIE_SOUL"
        title = "Cú Đêm Indie Hoài Niệm"
        tagline = "Khi thành phố tắt đèn, playlist tâm trạng của bạn mới thực sự lên tiếng."
    elif "lofi" in top_genre.lower() or (metrics["morning_pct"] + metrics["afternoon_pct"] >= 60.0 and "focus" in metrics["top_moods"]):
        code = "DEEP_FOCUS_ARCHITECT"
        title = "Kiến Trúc Sư Tập Trung (Lofi & Chill)"
        tagline = "Âm nhạc là dòng chảy giữ nhịp độ làm việc và sự tĩnh tại trong tâm trí bạn."
    elif repeat_score >= 62.0:
        code = "LOYAL_TRACK_DEVOTEE"
        title = "Kẻ Chung Thủy Với Bài Tủ"
        tagline = "Đã phải lòng giai điệu nào là nghe đi nghe lại đến thuộc từng nhịp thở."
    elif diversity >= 78.0:
        code = "SONIC_EXPLORER"
        title = "Nhà Thám Hiểm Đa Vũ Trụ Âm Nhạc"
        tagline = "Không giới hạn bản thân trong bất kỳ biên giới thể loại hay ngôn ngữ nào."
    else:
        code = "MODERN_VIBE_CURATOR"
        title = "Người Sành Điệu Bắt Sóng Cảm Xúc"
        tagline = "Sự pha trộn cân bằng giữa những bản hit bắt tai và góc riêng đầy tinh tế."

    # Quantitative Behavioral Traits
    traits = [
        (
            f"Bài hát nghe nhiều nhất: [{most_song['title']} — {most_song['artist']}]({most_song['youtube_url']}) "
            f"({most_song['plays']} lượt nghe)."
        ),
        (
            f"Bài hát nghe ít nhất: [{least_song['title']} — {least_song['artist']}]({least_song['youtube_url']}) "
            f"(chỉ {least_song['plays']} lượt nghe)."
        ),
        (
            f"Gu chủ đạo: {top_genre} chiếm ưu thế, đi cùng sắc thái cảm xúc '{moods_str}'."
        ),
        (
            f"Chỉ số chung thủy (Repeat Score): {repeat_score}/100 | Độ đa dạng thể loại (Shannon Entropy): {diversity}/100."
        ),
        (
            f"Nhịp sinh học âm nhạc: Cao điểm lúc {metrics['peak_hour']}h00 ({TIME_BUCKET_LABELS_VI.get(metrics['dominant_time_bucket'], '')}), "
            f"tỷ lệ nghe đêm khuya đạt {late_night}% ({vn_share}% nhạc Việt | {indie_pct}% Indie/Niche)."
        ),
    ]

    narrative = (
        f"Dựa trên {metrics['total_plays']} lượt nghe nhạc đã được lọc sạch từ hoạt động YouTube "
        f"(tương đương ~{metrics['total_listen_hours']} giờ thưởng thức âm nhạc và đã tự động loại bỏ "
        f"{metrics['non_music_videos_filtered']} lượt xem video phi âm nhạc), phong cách của bạn mang đậm dấu ấn của một **{title}**.\n\n"
        f"Trái tim playlist của bạn xoay quanh **{top_genre}**, dẫn đầu bởi nghệ sĩ **{top_artist}**. "
        f"Ca khúc được bạn 'cày' nhiều nhất là **[“{most_song['title']}” — {most_song['artist']}]({most_song['youtube_url']})** "
        f"với **{most_song['plays']} lần** phát lại, trong khi **[“{least_song['title']}” — {least_song['artist']}]({least_song['youtube_url']})** "
        f"là giai điệu ít được chạm tới nhất (chỉ **{least_song['plays']} lần** nghe). "
        f"Với chỉ số Repeat Loyalty đạt **{repeat_score}/100** cùng độ đa dạng thể loại **{diversity}/100**, "
        f"bạn là kiểu người {'vừa có một nhóm bài hát trú ẩn quen thuộc để tìm về mỗi khi cần đồng cảm, vừa biết đan xen các gia vị mới tùy tâm trạng' if 45 <= diversity <= 85 else 'có định hướng thẩm mỹ âm nhạc cực kỳ rõ nét và nhất quán'}.\n\n"
        f"Điểm thú vị nhất nằm ở đồng hồ sinh học: khung giờ vàng của bạn rơi vào khoảng **{metrics['peak_hour']}h**, "
        f"với **{late_night}%** thời lượng nghe diễn ra sau 23h đêm. Âm nhạc trên YouTube với bạn không chỉ là giải trí nền, "
        f"mà là không gian riêng tư để tập trung ban ngày và lắng đọng cảm xúc khi đêm xuống."
    )
    return code, title, tagline, traits, narrative


def generate_gemini_persona_narrative(
    metrics: dict[str, Any],
    rule_title: str,
    api_key: str,
    model_name: str = "gemini-2.5-flash",
    timeout: float = 25.0,
) -> str | None:
    """Call Google Gemini API to craft an expressive, personalized Music Wrapped narrative."""
    if not api_key:
        return None

    prompt = (
        "Bạn là một chuyên gia phân tích âm nhạc kiêm copywriter của 'YouTube Music Wrapped'. "
        "Hãy viết một bản phân tích 'Phong cách nghe nhạc' bằng tiếng Việt (khoảng 180 - 260 từ, chia 3 đoạn ngắn súc tích, "
        "giọng văn tinh tế, cuốn hút, sâu sắc) dựa CHÍNH XÁC trên dữ liệu thống kê sau đây (tuyệt đối không bịa số liệu, "
        "và hãy chèn link Markdown [Tên bài hát](youtube_url) cho cả bài hát nghe nhiều nhất lẫn bài hát nghe ít nhất):\n\n"
        f"- Nhãn phong cách gợi ý từ hệ thống thống kê: {rule_title}\n"
        f"- Tổng lượt nghe nhạc: {metrics['total_plays']} lượt (~{metrics['total_listen_hours']} giờ, qua {metrics['active_days']} ngày hoạt động)\n"
        f"- Bài hát nghe nhiều nhất: {json.dumps(metrics.get('most_played_song'), ensure_ascii=False)}\n"
        f"- Bài hát nghe ít nhất: {json.dumps(metrics.get('least_played_song'), ensure_ascii=False)}\n"
        f"- Top 5 bài hát nghe nhiều nhất: {json.dumps(metrics['top_songs'], ensure_ascii=False)}\n"
        f"- Top 5 bài hát nghe ít nhất: {json.dumps(metrics.get('least_played_songs', []), ensure_ascii=False)}\n"
        f"- Top nghệ sĩ: {json.dumps(metrics['top_artists'], ensure_ascii=False)}\n"
        f"- Top thể loại: {json.dumps(metrics['top_genres'], ensure_ascii=False)}\n"
        f"- Chỉ số chung thủy (Repeat Score): {metrics['repeat_loyalty_score']}/100\n"
        f"- Độ đa dạng thể loại (Genre Entropy): {metrics['genre_diversity_score']}/100\n"
        f"- Tỷ lệ màu sắc Indie: {metrics['indie_affinity_pct']}%, tỷ lệ nhạc Việt: {metrics['vietnamese_share_pct']}%\n"
        f"- Nhịp sinh học: Giờ cao điểm {metrics['peak_hour']}h, nghe đêm khuya (23h-5h): {metrics['late_night_pct']}%, "
        f"sáng: {metrics['morning_pct']}%, chiều: {metrics['afternoon_pct']}%, tối: {metrics['evening_pct']}%\n"
        f"- Mood chủ đạo: {', '.join(metrics['top_moods'])}\n"
    )

    endpoint = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent"
    try:
        with httpx.Client(timeout=timeout) as client:
            resp = client.post(
                endpoint,
                params={"key": api_key},
                json={
                    "contents": [{"parts": [{"text": prompt}]}],
                    "generationConfig": {"temperature": 0.7, "maxOutputTokens": 750},
                },
            )
            resp.raise_for_status()
            candidates = resp.json().get("candidates", [])
            if candidates:
                parts = candidates[0].get("content", {}).get("parts", [])
                text = "".join(p.get("text", "") for p in parts).strip()
                return text or None
    except httpx.HTTPError:
        return None
    return None


def build_and_persist_music_persona(settings: Settings | None = None) -> PersonaProfileResult:
    """Run BOTH Rule-based and Gemini LLM persona analyses and store into Warehouse + JSON."""
    cfg = settings or get_settings()
    metrics = compute_persona_metrics(cfg)
    code, title, tagline, traits, rule_narrative = build_rule_based_persona(metrics)

    llm_narrative = generate_gemini_persona_narrative(
        metrics=metrics,
        rule_title=title,
        api_key=cfg.gemini_api_key,
        model_name=cfg.gemini_model,
    )

    scalar_summary: dict[str, float | int | str] = {
        k: v
        for k, v in metrics.items()
        if isinstance(v, (int, float, str))
    }

    result = PersonaProfileResult(
        archetype_code=code,
        archetype_title=title,
        archetype_tagline=tagline,
        traits=traits,
        metrics_summary=scalar_summary,
        rule_based_narrative=rule_narrative,
        llm_narrative=llm_narrative,
        llm_model_used=cfg.gemini_model if llm_narrative else None,
    )

    # Save JSON snapshot for fast dashboard access
    out_json = cfg.warehouse_dir / "persona_profile.json"
    out_json.write_text(
        json.dumps(
            {
                "profile": result.model_dump(mode="json"),
                "detailed_metrics": metrics,
            },
            ensure_ascii=False,
            indent=2,
            default=str,
        ),
        encoding="utf-8",
    )

    most_song = metrics.get("most_played_song") or {}
    least_song = metrics.get("least_played_song") or {}

    # Also persist Gold table `mart_music_persona` inside DuckDB
    with duckdb.connect(str(cfg.duckdb_path)) as conn:
        conn.execute(
            """
            CREATE OR REPLACE TABLE mart_music_persona (
                generated_at TIMESTAMPTZ,
                archetype_code VARCHAR,
                archetype_title VARCHAR,
                archetype_tagline VARCHAR,
                most_played_song VARCHAR,
                most_played_youtube_url VARCHAR,
                least_played_song VARCHAR,
                least_played_youtube_url VARCHAR,
                repeat_loyalty_score DOUBLE,
                genre_diversity_score DOUBLE,
                indie_affinity_pct DOUBLE,
                late_night_pct DOUBLE,
                peak_hour INTEGER,
                traits_json VARCHAR,
                rule_based_narrative VARCHAR,
                llm_narrative VARCHAR,
                llm_model_used VARCHAR
            );
            """
        )
        conn.execute(
            """
            INSERT INTO mart_music_persona VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
            """,
            [
                result.generated_at.isoformat(),
                result.archetype_code,
                result.archetype_title,
                result.archetype_tagline,
                f"{most_song.get('title', '')} - {most_song.get('artist', '')}",
                most_song.get("youtube_url", ""),
                f"{least_song.get('title', '')} - {least_song.get('artist', '')}",
                least_song.get("youtube_url", ""),
                float(metrics["repeat_loyalty_score"]),
                float(metrics["genre_diversity_score"]),
                float(metrics["indie_affinity_pct"]),
                float(metrics["late_night_pct"]),
                int(metrics["peak_hour"]),
                json.dumps(result.traits, ensure_ascii=False),
                result.rule_based_narrative,
                result.llm_narrative,
                result.llm_model_used,
            ],
        )

    return result
