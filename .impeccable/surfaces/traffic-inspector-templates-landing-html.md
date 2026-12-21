---
version: 1
slug: "traffic-inspector-templates-landing-html"
primary_target: "traffic_inspector/templates/landing.html"
related_targets: ["traffic_inspector/static/landing.css","traffic_inspector/web.py"]
---

# Landing Page Surface Brief

- **Scope & Mode:** Whole public landing surface (`/` when unauthenticated, `/tentang` always) · Mode: **Persuade** (with high factual clarity for operational & pilot reviewers).
- **Audience & Job:** Operators, field technicians, and pilot stakeholders opening the Raspberry Pi 5 device URL on LAN to understand how Traffic Inspector works from camera stream to SQLite/CSV before signing in or deploying.
- **Primary Action:** Open `/masuk` ("Masuk ke Pemantauan") when logged out, or return to `/` ("Buka Beranda") when already authenticated; secondary path walks through architecture and Raspberry Pi 5 quick-start commands.
- **Proof & Content:** Live-toggleable ROI & counting-line vision artboard using real frame 1245 of `data/traffic-highway.mp4` and real YOLO26n + ByteTrack detections, unified 2x2 capability drafting matrix, faithful HTML/SVG previews of Sumber/Monitor, Dashboard (with unobserved interval hatching), and Riwayat CSV, Raspberry Pi 5 dual-`systemd` architecture bento, and factual `<details>` FAQ. Zero fabricated testimonials, pricing, or unverified accuracy claims.
- **Direction & Memorable Moment:** Nuance 2.0's drafting-table spatial rhythm (floating pill nav with live status dot, split hero + interactive corner-handled artboard, dot capability strip, stacked module showcases, bento process stepper, clean accordion FAQ) fused into Traffic Inspector's incumbent warm-stone daylight design system (`#f4f3f0`, `#ffffff`, `#1d1c1a`, `#2b59e8`, `#ffb020`, `Plus Jakarta Sans`).

## Asset Inventory

| Element | Medium | Path / Source |
|---|---|---|
| Brand mark & UI icons | Existing authored SVG | `traffic_inspector/static/logo.svg`, `traffic_inspector/static/icons.svg` |
| Hero camera inspection base frame | Repository video frame WebP + live SVG ROI/line/ByteTrack overlay | `traffic_inspector/static/img/demo-highway-frame.webp` |
| Edge Raspberry Pi 5 dual-service schematic | Authored semantic SVG + HTML diagram | Inline in `traffic_inspector/templates/landing.html` |
| Closing road backdrop accent | Existing project pixel-art raster | `traffic_inspector/static/img/scene.png` |
| Dashboard volume chart, composition bar, event table | Semantic HTML/CSS/SVG using web app tokens | Inline in `traffic_inspector/templates/landing.html` |
