# 🎧 YouTube Listening Activity & Music Persona — Data Engineering Project

Pipeline Data Engineering end-to-end theo dõi hoạt động xem/nghe trên **tài khoản YouTube thường (Web & Mobile App)**, tự động lọc bài hát khỏi video phi âm nhạc (vlog, gaming, tutorial), làm giàu thể loại nhạc và giải mã **Phong cách nghe nhạc** bằng cả **Thống kê Tập luật (Rule-based)** lẫn **AI LLM (Gemini API)**.

---

## 1. Kiến trúc hiện tại (Hướng 1 — Modern Local Stack) & Sẵn sàng nâng cấp Hướng 2

```text
[Google Takeout JSON/HTML] ──(Batch Backfill)───────┐
[YouTube Web Userscript]   ──(Live FastAPI Webhook)─┼─► BRONZE (Partitioned JSONL + Idempotent Parquet)
[ytmusicapi Poller]        ──(Account Incremental)──┘           │
                                                                ▼
                                              ENRICHMENT (Cache + YouTube API v3 + Last.fm + Classifier)
                                                                │
                                                                ▼
                                              DUCKDB RAW (raw.watch_events, raw.video_metadata)
                                                                │
                                                                ▼
                                              DBT SILVER & GOLD STAR SCHEMA
                                              (dim_songs, dim_artists, dim_genres, fct_plays, marts)
                                                                │
                                                                ▼
                                              DUAL PERSONA ENGINE (Rule-based Metrics + Gemini LLM)
                                                                │
                                                                ▼
                                              STREAMLIT DASHBOARD ("YouTube Music Wrapped")
```

> **Thiết kế sẵn cho Hướng 2 (Docker + MinIO + PostgreSQL):**
> Toàn bộ SQL trong `dbt_youtube_music/` đọc qua `{{ source('raw', ...) }}` chuẩn ANSI SQL (không khóa cứng đường dẫn file cục bộ trong SQL), và cấu hình lưu trữ được tách biệt qua `src/storage/lake.py` + `profiles.yml`.

---

## 2. Cách chạy nhanh trong 1 phút

> **Lưu ý trên Windows PowerShell:** Nếu máy bạn chặn chạy file `.ps1` (`ExecutionPolicy`), bạn không cần kích hoạt `.venv` mà gọi trực tiếp qua `.venv\Scripts\...` hoặc các file `.bat` đi kèm dưới đây (hoặc chạy `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` một lần nếu muốn dùng `Activate.ps1`).

### A. Chạy thử toàn bộ Pipeline ngay lập tức (với dữ liệu mẫu YouTube thực tế)
```powershell
.\.venv\Scripts\python.exe -m src.cli run-all --demo
# Hoặc dùng script gọn:
.\run_pipeline.bat --demo
```
Lệnh này thực hiện trọn vẹn 5 bước:
1. Sinh lịch sử xem YouTube 60 ngày (trộn cả nhạc Việt, Indie, Lofi, US-UK, Live Acoustic lẫn video học code, gaming, quảng cáo Google Ads) và nạp vào tầng **Bronze**.
2. Chạy **Enrichment** tách tên `Bài hát` / `Nghệ sĩ`, lọc bỏ video phi âm nhạc và gắn nhãn thể loại/mood.
3. Nạp dữ liệu vào schema `raw` của **DuckDB**.
4. Chạy **`dbt build`** xây dựng tầng Silver & Gold Star Schema kèm kiểm thử chất lượng dữ liệu (`dbt test`).
5. Tính toán chỉ số hành vi và sinh hồ sơ **Phong cách nghe nhạc** (Rule-based + Gemini LLM nếu có `GEMINI_API_KEY`).

### B. Mở giao diện Dashboard ("YouTube Music Wrapped")
```powershell
.\.venv\Scripts\streamlit.exe run dashboard/app.py
# Hoặc:
.\run_dashboard.bat
```

### C. Mở giao diện điều phối Dagster (Data Lineage & Lịch chạy tự động mỗi 6h)
```powershell
.\.venv\Scripts\dagster.exe dev -f orchestration/definitions.py
# Hoặc:
.\run_dagster.bat
```

---

## 3. Cách nạp dữ liệu tài khoản YouTube thật của bạn

Vì bạn nghe nhạc trên **Web / App YouTube thường**, dự án hỗ trợ kết hợp 3 nguồn:

1. **Lịch sử quá khứ đầy đủ (Web + App điện thoại) qua Google Takeout:**
   - Truy cập [Google Takeout](https://takeout.google.com/), chỉ tích chọn **YouTube và YouTube Music** -> chỉ chọn **Lịch sử (History)** (hỗ trợ cả định dạng mặc định `.html` lẫn `.json`, tiếng Việt lẫn tiếng Anh).
   - Bỏ file `watch-history.json` (hoặc `watch-history.html`) vào thư mục `data/landing_takeout/` (hoặc upload trực tiếp trên thanh Sidebar của Streamlit Dashboard).
   - Tạo file `.env` từ `.env.example` và điền `YOUTUBE_API_KEY`, `LASTFM_API_KEY`, `GEMINI_API_KEY` để dữ liệu thật được làm giàu chuẩn xác nhất, sau đó chạy:
     ```powershell
     python -m src.cli run-all
     ```

2. **Theo dõi tự động trực tiếp khi xem trên trình duyệt `youtube.com`:**
   - Chạy FastAPI Webhook Collector:
     ```powershell
     uvicorn src.ingestion.youtube_web_tracker:app --port 8765
     ```
   - Cài đặt script [tools/youtube_web_userscript.user.js](tools/youtube_web_userscript.user.js) vào Tampermonkey/Violentmonkey. Mỗi khi bạn nghe một video trên `youtube.com` từ 30 giây trở lên, sự kiện sẽ tự động đổ về tầng Bronze!

3. **Đồng bộ định kỳ từ tài khoản Google (`ytmusicapi`):**
   - Các video thuộc danh mục Âm nhạc xem trên App YouTube điện thoại cũng được Google tự đồng bộ vào lịch sử nhạc của tài khoản. Chỉ cần tạo file xác thực `browser.json` theo hướng dẫn của `ytmusicapi` và đặt ở thư mục gốc để job tự động kéo về.
