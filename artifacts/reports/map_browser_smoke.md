# SmartEV Map-Centered Gradio Smoke Check

- **Timestamp:** 2026-12-28T18:52:30+05:00
- **Environment:** Windows, Python 3.13.9, gradio 5.50.0
- **GEMINI_API_KEY:** Absent (explicitly cleared)
- **Binding:** `127.0.0.1:7870`, `share=False`
- **Result:** `HTTP_STATUS: 200`, `HAS_MAP_TAB: True` (`"Map-Centered Interactive Demo"` present in served HTML), `SERVER_CLOSED: True`.
- **Map Library Spike:** Used self-contained interactive SVG + vanilla JS inside `<iframe srcdoc="..." sandbox="allow-scripts">` in `gr.HTML` so pan/zoom/marker-click popups work 100% offline in Gradio 5.50.0 without external CDN tiles or scripts.
