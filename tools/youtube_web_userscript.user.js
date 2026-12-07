// ==UserScript==
// @name         YouTube Web Activity -> Local DE Pipeline Tracker
// @namespace    http://tampermonkey.net/
// @version      0.1.0
// @description  Gửi sự kiện xem video trên youtube.com (khi xem >= 30 giây) về FastAPI Bronze Collector
// @match        https://www.youtube.com/*
// @grant        GM_xmlhttpRequest
// @connect      127.0.0.1
// ==/UserScript==

(function () {
    "use strict";

    const ENDPOINT = "http://127.0.0.1:8765/api/v1/events";
    let lastSentVideoId = null;
    let watchTimer = null;

    function getVideoIdFromUrl() {
        const params = new URLSearchParams(window.location.search);
        return params.get("v");
    }

    function scheduleSend() {
        if (watchTimer) clearTimeout(watchTimer);
        const videoId = getVideoIdFromUrl();
        if (!videoId || videoId === lastSentVideoId) return;

        // Chỉ ghi nhận khi thực sự xem/nghe bài hát từ 30 giây trở lên
        watchTimer = setTimeout(() => {
            const currentId = getVideoIdFromUrl();
            if (!currentId || currentId !== videoId) return;

            const titleEl = document.querySelector("h1.ytd-watch-metadata yt-formatted-string");
            const channelEl = document.querySelector("#channel-name a");
            const payload = {
                video_id: currentId,
                raw_title: titleEl ? titleEl.textContent.trim() : document.title.replace(" - YouTube", ""),
                channel_name: channelEl ? channelEl.textContent.trim() : "Unknown Channel",
                video_url: window.location.href,
                played_at: new Date().toISOString()
            };

            GM_xmlhttpRequest({
                method: "POST",
                url: ENDPOINT,
                headers: { "Content-Type": "application/json" },
                data: JSON.stringify(payload),
                onload: function () {
                    lastSentVideoId = currentId;
                }
            });
        }, 30000);
    }

    window.addEventListener("yt-navigate-finish", scheduleSend);
    scheduleSend();
})();
