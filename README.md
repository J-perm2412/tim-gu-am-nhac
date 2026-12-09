# 🎧 Tìm Gu Âm Nhạc — YouTube Music Analytics & Persona Pipeline

[![Data Engineering Pipeline CI](https://github.com/J-perm2412/tim-gu-am-nhac/actions/workflows/ci.yml/badge.svg)](https://github.com/J-perm2412/tim-gu-am-nhac/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)
![DuckDB](https://img.shields.io/badge/Warehouse-DuckDB-FFF000?logo=duckdb&logoColor=black)
![dbt](https://img.shields.io/badge/Transformation-dbt-FF694B?logo=dbt&logoColor=white)
![Dagster](https://img.shields.io/badge/Orchestration-Dagster-6750A4)
![Streamlit](https://img.shields.io/badge/Dashboard-Streamlit-FF4B4B?logo=streamlit&logoColor=white)

Dự án **Data Engineering end-to-end** theo dõi hoạt động xem và nghe nhạc trên tài khoản **YouTube (Web & Mobile App)**, tự động tách biệt bài hát khỏi các video phi âm nhạc, chuẩn hóa thông tin nghệ sĩ/thể loại vào kho dữ liệu **Star Schema**, từ đó thống kê thói quen thưởng thức và giải mã **Phong cách nghe nhạc (Music Persona)** của người dùng.

---

## 📌 Bài toán kỹ thuật

Khác với các nền tảng chuyên biệt như Spotify, việc phân tích hành vi nghe nhạc trên YouTube đặt ra nhiều thách thức thực tế về kỹ thuật dữ liệu:

1. **Giới hạn API lịch sử cá nhân:** YouTube Data API v3 không mở endpoint truy xuất trực tiếp `Watch History` của tài khoản cá nhân.
2. **Nhiễu dữ liệu đa nội dung:** Lịch sử xem YouTube trộn lẫn âm nhạc với vlog, gaming, tin tức, podcast, video học tập và quảng cáo.
3. **Metadata phi cấu trúc:** Tiêu đề video YouTube không tuân theo chuẩn `Artist - Track` cố định mà chứa nhiều hậu tố nhiễu (`[Official MV]`, `(Lyrics Video)`, `4K`, `Live Session`,...).
4. **Thiếu nhãn thể loại chi tiết:** Danh mục mặc định của YouTube chỉ dừng ở nhãn chung `Music (categoryId=10)`, cần làm giàu (enrichment) từ nhiều nguồn để phân tách cụ thể *V-Pop, Indie, Ballad, R&B, Hip-Hop, Lofi, City Pop,...*

---

## 🏗️ Kiến trúc hệ thống (Medallion ELT Architecture)

```mermaid
flowchart TD
    subgraph Sources["1. Data Sources (Hybrid Ingestion)"]
        A1["Google Takeout<br/>(watch-history.json / .html)"]
        A2["YouTube Web Userscript<br/>(FastAPI Live Webhook)"]
        A3["Account Sync Poller<br/>(ytmusicapi)"]
    end

    subgraph Bronze["2. Bronze Layer (Raw Data Lake)"]
        B1["Immutable Partitioned JSONL<br/>(dt=YYYY-MM-DD)"]
        B2["Idempotent Parquet Tables &<br/>SHA-256 Checksum State"]
    end

    subgraph Enrich["3. Metadata & Genre Enrichment"]
        C1["Title Cleaner & Music Classifier<br/>(Lọc bỏ Vlog / Gaming / Tutorial / Ads)"]
        C2["YouTube Data API v3 + Last.fm API<br/>(Persistent Video Metadata Cache)"]
    end

    subgraph Warehouse["4. Silver & Gold Warehouse (DuckDB + dbt)"]
        D1["Silver: Staging & Cross-source Deduplication"]
        D2["Gold Star Schema:<br/>fct_plays • dim_songs • dim_artists • dim_genres"]
        D3["Analytical Marts & 12 dbt Quality Tests"]
    end

    subgraph Serving["5. Persona Analytics & Serving"]
        E1["Dual Music Persona Engine<br/>(Statistical Rule-based + Gemini LLM)"]
        E2["Streamlit Interactive Dashboard"]
        E3["Dagster Asset Orchestration (6h Schedule)"]
    end

    A1 & A2 & A3 --> B1 --> B2
    B2 --> C1 --> C2
    B2 & C2 --> D1 --> D2 --> D3
    D3 --> E1 --> E2
    E3 -.->|"Điều phối & Lập lịch"| B1 & C1 & D2 & E1
```

---

## 🛠️ Công nghệ sử dụng (Tech Stack)

| Tầng xử lý | Công nghệ | Vai trò chính |
| :--- | :--- | :--- |
| **Ingestion** | `Python`, `FastAPI`, `ytmusicapi`, `BeautifulSoup4` | Nạp lịch sử quá khứ (Batch Takeout), bắt sự kiện xem trực tiếp từ trình duyệt (Webhook) và đồng bộ định kỳ |
| **Data Contracts** | `Pydantic v2` | Kiểm định kiểu dữ liệu đầu vào và băm khóa định danh `event_id` chống trùng lặp (Idempotency) |
| **Storage & DWH** | `Parquet`, `DuckDB` | Lưu trữ phân vùng dữ liệu thô và kho dữ liệu phân tích OLAP hiệu năng cao |
| **Transformation** | `dbt-core`, `dbt-duckdb` | Chuẩn hóa múi giờ, khử trùng xuyên nguồn, xây dựng mô hình Kimball Star Schema và kiểm thử dữ liệu (`dbt test`) |
| **Enrichment** | `YouTube Data API v3`, `Last.fm API`, `httpx` | Truy vấn batch metadata (50 IDs/request), phân loại âm nhạc đa tín hiệu và gắn nhãn thể loại/mood có cơ chế cache |
| **Persona Engine** | `Rule-based Scoring`, `Google Gemini API` | Tính toán các chỉ số hành vi thống kê và sinh bản phân tích cá tính âm nhạc |
| **Orchestration** | `Dagster` | Quản lý Software-Defined Assets, theo dõi Data Lineage và tự động lập lịch chạy mỗi 6 giờ |
| **Visualization** | `Streamlit`, `Plotly` | Giao diện trực quan hóa xếp hạng bài hát, thể loại, bản đồ nhiệt khung giờ nghe và hồ sơ gu âm nhạc |
| **Testing & CI** | `pytest`, `GitHub Actions` | Kiểm thử đơn vị, kiểm thử tích hợp end-to-end và tự động build `dbt` trên CI |

---

## 📊 Mô hình dữ liệu & Giải mã Phong cách nghe nhạc

### 1. Kho dữ liệu Star Schema (`dbt_youtube_music`)
- **Staging & Intermediate (`Silver`):**
  - `stg_watch_events`: Chuẩn hóa thời gian về múi giờ địa phương (`UTC+7`), trích xuất ngày, thứ, giờ và khung giờ trong ngày (`morning`, `afternoon`, `evening`, `late_night`).
  - `stg_video_metadata`: Chuẩn hóa thông tin bài hát, nghệ sĩ, thời lượng, lượt xem và cờ phân loại âm nhạc.
  - `int_music_plays_deduped`: Lọc chỉ giữ nội dung âm nhạc (`is_music = TRUE`) và khử các bản ghi trùng lặp xuyên nguồn trong cửa sổ 120 giây.
- **Core Warehouse & Marts (`Gold`):**
  - `fct_plays`: Bảng Fact lưu từng lượt nghe nhạc hợp lệ cùng thời lượng thưởng thức ước tính.
  - `dim_songs`, `dim_artists`, `dim_genres`: Các bảng chiều lưu thuộc tính bài hát, mức độ phổ biến (`indie_niche`, `popular`, `mainstream_megahit`), nghệ sĩ và thể loại.
  - `mart_top_songs`, `mart_least_played_songs`, `mart_top_genres`, `mart_listening_rhythm`, `mart_music_persona`: Các bảng tổng hợp xếp hạng bài hát nghe nhiều nhất/ít nhất (kèm đường link YouTube trực tiếp), thể loại, khung giờ và hồ sơ hành vi phục vụ Dashboard.

### 2. Các chiều phân tích "Phong cách nghe nhạc" (Music Persona)
Hệ thống kết hợp **thuật toán thống kê tập luật (Rule-based)** và **AI LLM (Gemini API)** dựa trên 5 chỉ số định lượng:
- **Repeat Loyalty Score (0–100):** Đo mức độ "chung thủy" nghe lặp lại nhóm bài hát yêu thích so với xu hướng khám phá bài mới.
- **Genre Diversity — Shannon Entropy (0–100):** Đo độ đa dạng thể loại âm nhạc bằng công thức Entropy chuẩn hóa.
- **Circadian Listening Rhythm:** Phân tích khung giờ vàng và tỷ lệ nghe nhạc đêm khuya (`23:00 - 05:00`).
- **Indie vs. Mainstream Affinity:** Tỷ trọng thưởng thức các ca khúc Indie/Niche dựa trên phân tầng lượt xem và dòng nhạc.
- **Language & Mood Footprint:** Tỷ trọng ngôn ngữ âm nhạc (Việt Nam, US-UK, Hàn, Nhật, Instrumental) và nhóm cảm xúc chủ đạo (`chill`, `melancholic`, `acoustic`, `energetic`, `nostalgic`).

---

## 📂 Cấu trúc thư mục

```text
tim-gu-am-nhac/
├── .github/workflows/ci.yml        # Pipeline CI tự động chạy pytest & dbt build
├── dashboard/
│   └── app.py                      # Giao diện Streamlit Dashboard
├── data/                           # Local Data Lake & DuckDB Warehouse (gitignored)
│   ├── landing_takeout/            # Thư mục đặt file watch-history.json / .html
│   ├── bronze/                     # Raw JSONL theo ngày & bảng Parquet tổng hợp
│   ├── cache/                      # Bộ nhớ đệm metadata theo video_id (tiết kiệm quota API)
│   ├── state/                      # Lưu watermark & file checksum chống nạp trùng
│   └── warehouse/                  # File DuckDB & snapshot hồ sơ Persona
├── dbt_youtube_music/              # Dự án dbt (Staging -> Intermediate -> Star Schema Marts)
│   ├── dbt_project.yml
│   ├── profiles.yml
│   └── models/
│       ├── staging/
│       ├── intermediate/
│       └── marts/
├── orchestration/
│   └── definitions.py              # Định nghĩa Dagster Assets, Job & Schedule 6h
├── src/
│   ├── config.py                   # Quản lý cấu hình & biến môi trường
│   ├── cli.py                      # CLI thực thi trọn gói pipeline
│   ├── schemas/models.py           # Pydantic Data Contracts
│   ├── storage/                    # Lớp đọc/ghi Bronze Lake & đồng bộ bảng Raw DuckDB
│   ├── ingestion/                  # Bộ nạp Google Takeout, FastAPI Webhook, YTMusic Poller & Demo Seed
│   ├── enrichment/                 # Bộ làm sạch tiêu đề, lọc nhạc, YouTube API & Last.fm Enricher
│   └── persona/                    # Tính toán chỉ số hành vi & phân loại gu nhạc (Rule-based + Gemini)
├── tests/
│   └── test_pipeline.py            # Bộ kiểm thử tự động pytest
├── tools/
│   └── youtube_web_userscript.user.js  # Userscript gửi sự kiện nghe nhạc trực tiếp từ youtube.com
├── .env.example                    # Mẫu khai báo biến môi trường & API Keys
└── pyproject.toml                  # Khai báo thư viện & cấu hình dự án
```

---

## 🚀 Hướng dẫn cài đặt & Sử dụng

### 1. Cài đặt môi trường
Yêu cầu **Python 3.11+**. Mở terminal tại thư mục dự án:

```powershell
git clone https://github.com/J-perm2412/tim-gu-am-nhac.git
cd tim-gu-am-nhac

python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\pip.exe install -e ".[dev]"
```

### 2. Chạy nhanh toàn bộ Pipeline với dữ liệu mẫu
Nếu chưa chuẩn bị sẵn file lịch sử cá nhân, bạn có thể chạy thử toàn bộ quy trình (sinh 420 sự kiện xem YouTube mẫu -> lọc nhạc & làm giàu thể loại -> build `dbt` Star Schema -> phân tích Phong cách nghe nhạc) chỉ bằng một lệnh:

```powershell
.\run_pipeline.bat --demo
# Hoặc trên Linux/macOS:
# python -m src.cli run-all --demo
```

### 3. Khởi chạy Dashboard & Dagster UI

```powershell
# Mở giao diện phân tích Streamlit (http://localhost:8501)
.\run_dashboard.bat

# Mở giao diện quản lý pipeline Dagster (http://localhost:3000)
.\run_dagster.bat
```

---

## 📥 Nạp dữ liệu tài khoản YouTube thật

1. **Cấu hình API Keys (Khuyến nghị):**
   Sao chép `.env.example` thành `.env` và điền các khóa API để làm giàu thể loại chính xác nhất và kích hoạt phân tích AI:
   - `YOUTUBE_API_KEY`: Lấy tại Google Cloud Console (*YouTube Data API v3*).
   - `LASTFM_API_KEY`: Đăng ký miễn phí tại [Last.fm API](https://www.last.fm/api/account/create).
   - `GEMINI_API_KEY`: Lấy tại [Google AI Studio](https://aistudio.google.com/apikey) *(nếu để trống, hệ thống vẫn chạy đầy đủ bộ phân tích Rule-based miễn phí)*.

2. **Nguồn 1 — Nạp toàn bộ lịch sử xem từ Google Takeout (Web & Mobile App):**
   - Truy cập [Google Takeout](https://takeout.google.com/), chỉ chọn **YouTube và YouTube Music** -> mục **Lịch sử (History)** (hỗ trợ cả định dạng `.json` và `.html`, giao diện tiếng Việt hoặc tiếng Anh).
   - Đặt file `watch-history.json` (hoặc `watch-history.html`) vào `data/landing_takeout/` (hoặc tải lên trực tiếp trên thanh Sidebar của Dashboard), sau đó chạy:
     ```powershell
     .\run_pipeline.bat --force
     ```

3. **Nguồn 2 — Theo dõi trực tiếp khi nghe trên trình duyệt `youtube.com`:**
   - Khởi chạy FastAPI Collector:
     ```powershell
     .\.venv\Scripts\uvicorn.exe src.ingestion.youtube_web_tracker:app --port 8765
     ```
   - Cài đặt `tools/youtube_web_userscript.user.js` vào tiện ích Tampermonkey/Violentmonkey. Mỗi khi bạn xem một video trên `youtube.com` từ 30 giây trở lên, sự kiện sẽ tự động được ghi nhận vào tầng Bronze.

4. **Nguồn 3 — Đồng bộ định kỳ qua `ytmusicapi`:**
   - Tạo file xác thực `browser.json` theo tài liệu của `ytmusicapi` tại thư mục gốc để pipeline tự động kéo các bài hát mới phát sinh trên tài khoản Google.

---

## 🧪 Kiểm thử chất lượng

```powershell
# Chạy bộ unit & integration tests
.\.venv\Scripts\pytest.exe -v

# Kiểm tra các mô hình SQL và 12 bài test ràng buộc dữ liệu trong dbt
.\.venv\Scripts\dbt.exe build --project-dir dbt_youtube_music --profiles-dir dbt_youtube_music
```
