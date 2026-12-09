from __future__ import annotations

import json
import sys
from pathlib import Path

import duckdb
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.cli import run_full_pipeline
from src.config import get_settings
from src.persona.persona_profiler import generate_gemini_persona_narrative

st.set_page_config(
    page_title="Tìm Gu Âm Nhạc | YouTube Music Persona Dashboard",
    page_icon="🎧",
    layout="wide",
)


def load_dashboard_data():
    cfg = get_settings()
    persona_file = cfg.warehouse_dir / "persona_profile.json"
    if not cfg.duckdb_path.exists() or not persona_file.exists():
        return None

    persona_payload = json.loads(persona_file.read_text(encoding="utf-8"))
    with duckdb.connect(str(cfg.duckdb_path), read_only=True) as conn:
        existing_tables = {
            r[0]
            for r in conn.execute(
                "SELECT table_name FROM information_schema.tables WHERE table_schema = 'main'"
            ).fetchall()
        }
        top_songs_df = conn.execute("SELECT * FROM mart_top_songs LIMIT 15").df()
        if "mart_least_played_songs" in existing_tables:
            least_songs_df = conn.execute(
                "SELECT * FROM mart_least_played_songs LIMIT 15"
            ).df()
        else:
            least_songs_df = conn.execute(
                "SELECT * FROM mart_top_songs ORDER BY play_count ASC, total_listen_minutes ASC LIMIT 15"
            ).df()

        # Đảm bảo cột youtube_url luôn tồn tại ngay cả trên DB cũ chưa rebuild
        for df in (top_songs_df, least_songs_df):
            if "youtube_url" not in df.columns and "song_key" in df.columns:
                df["youtube_url"] = "https://www.youtube.com/watch?v=" + df["song_key"].astype(str)

        top_genres_df = conn.execute("SELECT * FROM mart_top_genres").df()
        rhythm_df = conn.execute("SELECT * FROM mart_listening_rhythm").df()
        top_artists_df = conn.execute(
            """
            SELECT artist_name, COUNT(*) AS play_count,
                   ROUND(SUM(estimated_listen_minutes), 1) AS total_minutes,
                   COUNT(DISTINCT song_key) AS unique_songs
            FROM fct_plays
            GROUP BY artist_name
            ORDER BY play_count DESC
            LIMIT 10
            """
        ).df()
        lang_df = conn.execute(
            """
            SELECT language_region, COUNT(*) AS play_count
            FROM fct_plays
            GROUP BY language_region
            ORDER BY play_count DESC
            """
        ).df()

    return {
        "persona": persona_payload["profile"],
        "metrics": persona_payload["detailed_metrics"],
        "top_songs": top_songs_df,
        "least_songs": least_songs_df,
        "top_genres": top_genres_df,
        "rhythm": rhythm_df,
        "top_artists": top_artists_df,
        "languages": lang_df,
    }


# ========================== SIDEBAR CONTROLS ==========================
cfg = get_settings()
st.sidebar.title("⚙️ Điều khiển Pipeline")
st.sidebar.caption("Parquet • DuckDB • dbt • Dagster")

uploaded_file = st.sidebar.file_uploader(
    "Nạp Google Takeout (watch-history.json / .html)",
    type=["json", "html"],
)
if uploaded_file is not None:
    target_path = cfg.landing_takeout_dir / uploaded_file.name
    target_path.write_bytes(uploaded_file.getvalue())
    st.sidebar.success(f"Đã lưu {uploaded_file.name} vào landing zone!")

if st.sidebar.button("🚀 Chạy / Cập nhật Pipeline", use_container_width=True):
    with st.spinner("Đang chạy Ingestion -> Enrichment -> dbt Star Schema -> Persona..."):
        run_full_pipeline(use_demo_if_empty=True, force_takeout=True)
    st.rerun()

st.sidebar.divider()
st.sidebar.subheader("🤖 Gemini LLM Persona")
gemini_key_input = st.sidebar.text_input(
    "GEMINI_API_KEY (tùy chọn nếu chưa đặt trong .env)",
    value="",
    type="password",
)

# ========================== MAIN CONTENT ==========================
data = load_dashboard_data()

if data is None:
    st.title("🎧 Theo Dõi Hoạt Động Nghe Nhạc YouTube & Phân Tích Phong Cách")
    st.info(
        "Chưa có dữ liệu trong DuckDB Warehouse. Hãy tải file `watch-history.json` từ Google Takeout ở thanh bên trái, "
        "hoặc bấm nút dưới đây để khởi chạy toàn bộ pipeline với bộ dữ liệu mẫu YouTube thực tế."
    )
    if st.button("▶️ Khởi chạy ngay với Dữ liệu mẫu thực tế"):
        with st.spinner("Đang xây dựng Data Warehouse & Hồ sơ phong cách nghe nhạc..."):
            run_full_pipeline(use_demo_if_empty=True, force_takeout=True)
        st.rerun()
    st.stop()

persona = data["persona"]
metrics = data["metrics"]
top_songs_df = data["top_songs"]
least_songs_df = data["least_songs"]

# Hero Header
st.title(f"🎧 Phong cách nghe nhạc: {persona['archetype_title']}")
st.markdown(f"*{persona['archetype_tagline']}*")

kpi1, kpi2, kpi3, kpi4, kpi5 = st.columns(5)
kpi1.metric("Tổng lượt nghe nhạc", f"{metrics['total_plays']:,}")
kpi2.metric("Thời lượng thưởng thức", f"{metrics['total_listen_hours']} giờ")
kpi3.metric("Bài hát độc nhất", f"{metrics['unique_songs']:,}")
kpi4.metric("Thể loại nhạc", f"{metrics['unique_genres']:,}")
kpi5.metric(
    "Video phi âm nhạc đã lọc",
    f"{metrics['non_music_videos_filtered']:,}",
    help="Số lượt xem vlog, gaming, tutorial công nghệ trên YouTube thường đã được tầng Enrichment lọc bỏ.",
)

# ========================== SPOTLIGHT: MOST & LEAST PLAYED SONGS ==========================
if not top_songs_df.empty and not least_songs_df.empty:
    most_row = top_songs_df.iloc[0]
    least_row = least_songs_df.iloc[0]

    spot_most, spot_least = st.columns(2)
    with spot_most:
        with st.container(border=True):
            st.caption("🏆 BÀI HÁT ĐƯỢC NGHE NHIỀU NHẤT")
            st.markdown(f"### {most_row['clean_song_title']}")
            st.markdown(
                f"👤 **{most_row['artist_name']}** · 🎸 `{most_row['primary_genre']}` · "
                f"🔁 **{int(most_row['play_count'])} lượt nghe** (~{most_row['total_listen_minutes']} phút)"
            )
            st.link_button("▶️ Mở bài hát trên YouTube", str(most_row["youtube_url"]))

    with spot_least:
        with st.container(border=True):
            st.caption("🌱 BÀI HÁT ĐƯỢC NGHE ÍT NHẤT")
            st.markdown(f"### {least_row['clean_song_title']}")
            st.markdown(
                f"👤 **{least_row['artist_name']}** · 🎸 `{least_row['primary_genre']}` · "
                f"🔉 **{int(least_row['play_count'])} lượt nghe** (~{least_row['total_listen_minutes']} phút)"
            )
            st.link_button("▶️ Mở bài hát trên YouTube", str(least_row["youtube_url"]))

st.divider()

# ========================== DUAL PERSONA ENGINE ==========================
st.subheader("🧠 Giải mã Phong cách Nghe nhạc (Dual Engine: Thống kê Tập luật & AI LLM)")
col_radar, col_narratives = st.columns([1, 1.6])

with col_radar:
    categories = [
        "Độ chung thủy<br>(Repeat Score)",
        "Đa dạng thể loại<br>(Genre Entropy)",
        "Màu sắc Indie<br>(Indie Affinity)",
        "Nghe đêm khuya<br>(Late-Night %)",
        "Nhạc Việt<br>(VN Share %)",
    ]
    values = [
        metrics["repeat_loyalty_score"],
        metrics["genre_diversity_score"],
        metrics["indie_affinity_pct"],
        metrics["late_night_pct"],
        metrics["vietnamese_share_pct"],
    ]
    fig_radar = go.Figure(
        data=go.Scatterpolar(
            r=values + [values[0]],
            theta=categories + [categories[0]],
            fill="toself",
            name="Chỉ số hành vi",
        )
    )
    fig_radar.update_layout(
        polar=dict(radialaxis=dict(visible=True, range=[0, 100])),
        showlegend=False,
        margin=dict(l=35, r=35, t=30, b=30),
        height=340,
    )
    st.plotly_chart(fig_radar, use_container_width=True)

with col_narratives:
    tab_rule, tab_llm = st.tabs(
        ["📊 Phân tích Thống kê & Tập luật (Rule-based)", "✨ Phân tích Chuyên sâu bởi AI (Gemini LLM)"]
    )

    with tab_rule:
        st.markdown(persona["rule_based_narrative"])
        st.markdown("**Các đặc trưng định lượng nổi bật:**")
        for trait in persona["traits"]:
            st.markdown(f"- {trait}")

    with tab_llm:
        active_llm_text = persona.get("llm_narrative")
        if gemini_key_input and st.button("✨ Tạo phân tích mới bằng Gemini API"):
            with st.spinner("Đang gọi Gemini phân tích bảng Gold metrics..."):
                generated = generate_gemini_persona_narrative(
                    metrics=metrics,
                    rule_title=persona["archetype_title"],
                    api_key=gemini_key_input,
                    model_name=cfg.gemini_model,
                )
                if generated:
                    active_llm_text = generated
                else:
                    st.error("Không thể gọi Gemini API. Vui lòng kiểm tra lại API Key.")

        if active_llm_text:
            st.markdown(active_llm_text)
            st.caption(f"Model: `{persona.get('llm_model_used') or cfg.gemini_model}`")
        else:
            st.info(
                "Chưa cấu hình `GEMINI_API_KEY` trong file `.env`. "
                "Bạn có thể điền `GEMINI_API_KEY` ở thanh bên trái hoặc trong `.env` để mở khóa bài viết phân tích AI sinh động, "
                "trong khi bộ phân tích Thống kê Rule-based ở tab bên cạnh luôn hoạt động miễn phí 100%."
            )

st.divider()

# ========================== MOST/LEAST SONGS & TOP GENRES ==========================
col_songs, col_genres = st.columns([1.25, 1])

with col_songs:
    st.subheader("🎵 Xếp hạng Bài hát (Nghe nhiều nhất & Ít nhất)")
    tab_most_chart, tab_least_chart = st.tabs(
        ["🔥 Top Nghe nhiều nhất", "🌱 Top Nghe ít nhất"]
    )

    with tab_most_chart:
        top_songs_plot = top_songs_df.head(10).iloc[::-1].copy()
        top_songs_plot["label"] = (
            top_songs_plot["clean_song_title"] + " — " + top_songs_plot["artist_name"]
        )
        fig_songs = px.bar(
            top_songs_plot,
            x="play_count",
            y="label",
            color="primary_genre",
            orientation="h",
            labels={"play_count": "Số lượt nghe", "label": "Bài hát", "primary_genre": "Thể loại"},
            height=380,
        )
        fig_songs.update_layout(margin=dict(l=10, r=10, t=10, b=10))
        st.plotly_chart(fig_songs, use_container_width=True)

    with tab_least_chart:
        least_songs_plot = least_songs_df.head(10).iloc[::-1].copy()
        least_songs_plot["label"] = (
            least_songs_plot["clean_song_title"] + " — " + least_songs_plot["artist_name"]
        )
        fig_least = px.bar(
            least_songs_plot,
            x="play_count",
            y="label",
            color="primary_genre",
            orientation="h",
            labels={"play_count": "Số lượt nghe", "label": "Bài hát", "primary_genre": "Thể loại"},
            height=380,
        )
        fig_least.update_layout(margin=dict(l=10, r=10, t=10, b=10))
        st.plotly_chart(fig_least, use_container_width=True)

with col_genres:
    st.subheader("🎸 Thể loại nhạc nghe nhiều nhất")
    fig_genres = px.pie(
        data["top_genres"],
        values="play_count",
        names="genre_name",
        hole=0.45,
        height=430,
    )
    fig_genres.update_traces(textposition="inside", textinfo="percent+label")
    fig_genres.update_layout(margin=dict(l=10, r=10, t=10, b=10))
    st.plotly_chart(fig_genres, use_container_width=True)

# ========================== TOP ARTISTS & CIRCADIAN HEATMAP ==========================
col_artists, col_heatmap = st.columns([1, 1.4])

with col_artists:
    st.subheader("🎤 Top Nghệ sĩ yêu thích")
    fig_artists = px.bar(
        data["top_artists"].head(8).iloc[::-1],
        x="play_count",
        y="artist_name",
        orientation="h",
        text="play_count",
        labels={"play_count": "Số lượt nghe", "artist_name": "Nghệ sĩ"},
        height=360,
    )
    fig_artists.update_layout(margin=dict(l=10, r=10, t=10, b=10))
    st.plotly_chart(fig_artists, use_container_width=True)

with col_heatmap:
    st.subheader("🕒 Bản đồ Nhịp sinh học Âm nhạc (Thứ x Giờ trong ngày)")
    rhythm = data["rhythm"]
    day_order = ["Thứ 2", "Thứ 3", "Thứ 4", "Thứ 5", "Thứ 6", "Thứ 7", "Chủ nhật"]
    pivot = (
        rhythm.pivot_table(
            index="day_name_vi",
            columns="hour_of_day",
            values="play_count",
            aggfunc="sum",
            fill_value=0,
        )
        .reindex(day_order, fill_value=0)
        .reindex(columns=list(range(24)), fill_value=0)
    )
    fig_heat = px.imshow(
        pivot,
        labels=dict(x="Giờ trong ngày (0h - 23h)", y="Thứ", color="Lượt nghe"),
        aspect="auto",
        color_continuous_scale="Magma",
        height=360,
    )
    fig_heat.update_layout(margin=dict(l=10, r=10, t=10, b=10))
    st.plotly_chart(fig_heat, use_container_width=True)

# ========================== DETAILED TABLES WITH YOUTUBE LINKS ==========================
st.divider()
st.subheader("🔗 Danh sách Bài hát chi tiết & Đường dẫn YouTube")

display_cols = [
    "clean_song_title",
    "artist_name",
    "primary_genre",
    "play_count",
    "total_listen_minutes",
    "youtube_url",
    "last_played_at",
]

song_col_config = {
    "clean_song_title": st.column_config.TextColumn("Tên bài hát"),
    "artist_name": st.column_config.TextColumn("Nghệ sĩ"),
    "primary_genre": st.column_config.TextColumn("Thể loại"),
    "play_count": st.column_config.NumberColumn("Số lượt nghe"),
    "total_listen_minutes": st.column_config.NumberColumn("Tổng phút nghe", format="%.1f"),
    "youtube_url": st.column_config.LinkColumn(
        "Link YouTube",
        display_text="▶️ Mở trên YouTube",
    ),
    "last_played_at": st.column_config.DatetimeColumn("Lần nghe gần nhất"),
}

tab_tbl_most, tab_tbl_least = st.tabs(
    ["🔥 Bảng Bài hát Nghe nhiều nhất", "🌱 Bảng Bài hát Nghe ít nhất"]
)

with tab_tbl_most:
    cols_most = [c for c in display_cols if c in top_songs_df.columns]
    st.dataframe(
        top_songs_df[cols_most],
        column_config=song_col_config,
        hide_index=True,
        use_container_width=True,
    )

with tab_tbl_least:
    cols_least = [c for c in display_cols if c in least_songs_df.columns]
    st.dataframe(
        least_songs_df[cols_least],
        column_config=song_col_config,
        hide_index=True,
        use_container_width=True,
    )
