---
name: Traffic Inspector
description: Warm-stone daylight design system for local edge traffic monitoring and calibration on Raspberry Pi 5.
colors:
  window: "#f4f3f0"
  surface: "#ffffff"
  surface-2: "#f9f8f6"
  hover: "#efeeea"
  selected: "#e7e5e0"
  border: "#e8e6e1"
  border-strong: "#d9d6cf"
  ink: "#1d1c1a"
  ink-2: "#3f3d39"
  muted: "#6b675f"
  faint: "#a8a49b"
  accent: "#2b59e8"
  accent-hover: "#1e46c7"
  accent-soft: "#edf1fd"
  orange: "#e8620c"
  orange-soft: "#fff1e7"
  roi-amber: "#ffb020"
  violet: "#7b55d8"
  violet-soft: "#f3effc"
  bus-teal: "#11917a"
  bus-teal-soft: "#e6f6f2"
  good: "#1d7f48"
  good-soft: "#e8f5ed"
  warn: "#a75a06"
  warn-soft: "#fdf3e2"
  bad: "#c0342a"
  bad-soft: "#fdeeec"
  stage-dark: "#15161a"
typography:
  display:
    fontFamily: "'Plus Jakarta Sans', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif"
    fontSize: "clamp(2.05rem, 3.5vw, 3.05rem)"
    fontWeight: 760
    lineHeight: 1.09
    letterSpacing: "-0.034em"
  headline:
    fontFamily: "'Plus Jakarta Sans', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif"
    fontSize: "clamp(1.55rem, 2.5vw, 2.1rem)"
    fontWeight: 740
    lineHeight: 1.16
    letterSpacing: "-0.028em"
  title:
    fontFamily: "'Plus Jakarta Sans', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif"
    fontSize: "17px"
    fontWeight: 680
    lineHeight: 1.3
    letterSpacing: "-0.018em"
  body:
    fontFamily: "'Plus Jakarta Sans', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif"
    fontSize: "15px"
    fontWeight: 400
    lineHeight: 1.5
  mono:
    fontFamily: "ui-monospace, 'SF Mono', SFMono-Regular, Menlo, Consolas, monospace"
    fontSize: "12px"
    fontWeight: 500
    lineHeight: 1.4
rounded:
  control: "9px"
  card: "14px"
  window: "18px"
spacing:
  frame: "12px"
  panel-pad: "20px"
  section-gap: "clamp(64px, 7.5vw, 96px)"
components:
  button-primary:
    backgroundColor: "{colors.ink}"
    textColor: "{colors.surface}"
    rounded: "{rounded.control}"
    padding: "7px 13px"
    height: "38px"
  button-secondary:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.ink}"
    rounded: "{rounded.control}"
    padding: "7px 13px"
    height: "38px"
  pill-good:
    backgroundColor: "{colors.good-soft}"
    textColor: "{colors.good}"
    rounded: "7px"
    padding: "3px 9px"
    height: "26px"
  panel:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.ink}"
    rounded: "{rounded.card}"
    padding: "{spacing.panel-pad}"
---

# Traffic Inspector Design System

## Overview

**Creative North Star: "The Daylight Calibration Desk"**

Traffic Inspector treats traffic vision software as an honest physical instrument rather than a dark-mode surveillance movie wall or a glossy cloud SaaS dashboard. Operators and field technicians inspect camera feeds on laptops and phones in bright offices or roadside LAN setups; the interface responds with warm stone paper grounds, high-contrast ink typography, crisp 1px architectural seams, and unmistakable semantic colors reserved strictly for data, camera status, and calibration geometry.

Across both the public landing surface (`/` unauthenticated, `/tentang`) and the authenticated operator workspace (`/`, `/dashboard`, `/monitor`, `/riwayat`, `/sumber`, `/akun`), the visual language unifies two layers: calm paper panels for reading metrics and logs, and dark precision viewports for framing live 16:9 camera feeds, polygon ROIs, and counting lines.

**Key Characteristics:**
- Daylight-first warm stone surfaces paired with dark `#15161a` camera stages so video feeds and vector ROI lines command immediate focus.
- Drafting-table geometry cues—1px hairline seams, normalized `[0..1]` coordinate badges, and corner handle squares echoing polygon calibration points.
- Strict semantic separation between normal traffic volume (cobalt blue), peak intervals and ROI geometry (orange/amber), healthy active streams (emerald green), and unobserved intervals (diagonal stone hatching).
- Self-hosted variable `Plus Jakarta Sans` with `tabular-nums` across every count, timestamp, coordinate, and table column.

## Colors

- **Primary & Data Accents:** Cobalt blue (`accent`) leads interactive focus rings, primary chart bars, active toggle states, and car category markers. Signal orange (`orange`) marks peak volume intervals and motorcycle markers, while calibration amber (`roi-amber`) draws ROI polygons and counting-line highlights over dark video frames. Violet (`violet`) and bus teal (`bus-teal`) complete the four-class vehicle palette (Mobil, Motor, Truk, Bus).
- **Primary Action Ink:** Primary action buttons deliberately use deep warm ink (`ink`) rather than saturated blue so primary CTAs hold crisp editorial weight while blue stays dedicated to active telemetry and links.
- **Neutrals:** Warm stone grounds (`window`, `surface-2`) frame pure white working sheets (`surface`), separated by subtle warm borders (`border` for interior seams, `border-strong` for outer interactive edges). Readable copy uses `ink`, `ink-2`, and `muted`; `faint` is restricted to decorative dividers and icon accents, never body copy.
- **Status Semantic Triads:** Healthy live camera states pair `good` on `good-soft`; reconnecting or stale frames pair `warn` on `warn-soft`; offline workers or errors pair `bad` on `bad-soft`.

**The Data-Reserved Color Rule.** Saturated hues appear only when encoding vehicle class, peak/coverage state, camera health, or calibration geometry—never as decorative card washes or gradient headlines.

**The Unobserved Hatch Rule.** Missing camera coverage is rendered as a diagonal stone hatch pattern rather than empty white space or a zero-height bar, making "0 vehicles observed" visually distinct from "camera disconnected".

## Typography

- **Primary Voice:** Self-hosted `Plus Jakarta Sans` (weights 400–760) handles every heading, control, metric, and paragraph. Display headlines on the landing page tighten tracking (`-0.034em`) with `text-wrap: balance`, while workspace headings stay compact (`24px–28px`) so data tables and video feeds remain above the fold.
- **Technical Monospace:** System UI monospace (`mono`) is reserved exclusively for normalized coordinates, CLI commands, SQLite/systemd identifiers, and timestamps.
- **Numeric Discipline:** Every metric card, table cell, clock, coordinate input, and chart axis sets `font-variant-numeric: tabular-nums` so live counts never jitter horizontally.

**The Self-Supporting Heading Rule.** Section and hero headings speak directly without uppercase kicker or eyebrow labels stacked above them.

## Layout

- **Operator Shell:** Authenticated routes float a two-column rounded window (`244px` sidebar + scrollable white `.workspace` sheet, `1480px` max content width) over the pixel-art highway backdrop (`scene.png`) on desktop, collapsing cleanly to a sticky top header and 4-item bottom navigation bar below `720px`.
- **Public Landing Surface:** Uses a centered `1180px` drafting grid with subtle vertical margin hairlines, a sticky translucent pill navbar, a two-column first-viewport split (thesis left, live-toggleable 16:9 vision artboard right), a 3-column capability rail, a unified 2×2 drafting matrix, stacked split module showcases, and a 12-column Raspberry Pi 5 architecture bento.
- **Responsive Breakpoints:** `1180px` (compact sidebar padding), `980px` (two-column metric grids, single-column showcases and bento stacks), `720px` (full-bleed mobile shell, single-column matrix with horizontal dividers, stacked architecture nodes, connected left-rail process timeline, and two-column event row reflow), and `420px` (compact technical grids).

## Elevation & Depth

- **Tonal & Hairline Layering:** Depth comes primarily from stepping between warm stone (`window`), secondary stone (`surface-2`), and crisp white (`surface`) bounded by `1px solid` warm borders.
- **Restrained Realistic Shadows:** Working panels carry a whisper-light contact shadow (`0 1px 2px rgb(28 25 20 / 4%)`), while floating shell windows and the hero vision artboard use a soft offset ambient shadow (`0 12px 40px -12px rgb(20 30 60 / 35%)`). Translucent sticky bars use `backdrop-filter: blur(8px–10px)` over `92%` white solely to maintain legibility over scrolling content.

## Shapes

- **Three-Tier Radius Hierarchy:** Outer floating windows use `18px` (`window`), content panels and showcases use `14px` (`card`), and interactive buttons, inputs, and nav links use `9px` (`control`).
- **Drafting Corner Handles:** Featured calibration and capability frames place `9px × 9px` square corner vertices (`1.75px solid` cobalt border on white fill) at their four corners, referencing the interactive ROI polygon handles in `/sumber`.

## Components

### Buttons
- **Shape:** Rounded rectangle (`9px` radius), `38px` default height (`34px` compact, `42px–44px` hero/login and mobile touch targets).
- **Primary:** Deep warm ink background (`#1d1c1a`), white text, subtle top inner highlight, darkening to `#000000` on hover with `1px` active press translation.
- **Secondary:** White surface background with strong stone border (`#d9d6cf`), shifting to `#f9f8f6` on hover and `2px solid #2b59e8` focus ring on `:focus-visible`.

### Chips
- **Style:** Compact status pills (`26px` height, `7px` radius, `12px` semibold) leading with a `6px` circular status dot.
- **State:** Neutral (`#f1f0ec`), healthy (`good-soft` with a `3px` translucent green halo around the dot), warning (`warn-soft`), and error (`bad-soft`).

### Cards / Containers
- **Corner Style:** `14px` radius (`11px` for inner UI specimens).
- **Background:** White (`#ffffff`) over `#f4f3f0` window ground, or `#f9f8f6` radial-dot drafting canvas inside preview wells.
- **Shadow Strategy:** `1px solid` stone border plus subtle `1px` contact shadow; internal groupings divide via `1px solid` or `1px dashed` hairlines rather than nesting cards inside cards.

### Inputs / Fields
- **Style:** `40px` minimum height, `9px` radius, `#d9d6cf` border on `#ffffff` background with subtle inset top shadow.
- **Focus:** Border shifts to cobalt (`#2b59e8`) with a `3px` soft cobalt halo (`rgb(43 89 232 / 18%)`).

### Navigation
- **Operator Workspace:** Grouped vertical sidebar links (`38px` height, `#e7e5e0` active pill, `650` weight) on desktop; fixed 4-tab bottom bar + header icon buttons on mobile.
- **Public Landing:** Sticky floating bar (`58px` height, `14px` radius) holding the brand mark, live device status pill, section anchor links, and primary login/workspace CTA.

### Vision Artboard & Toggle Switch
- **Character:** Signature 16:9 dark stage (`#15161a`) framed inside a corner-handled panel with a top toolbar housing a pill toggle switch (`34px × 20px`, shifting from `#cfccc5` to `#2b59e8` when checked) that smoothly reveals or hides vector ROI polygons, counting lines, and vehicle tracking tags.

## Do's and Don'ts

### Do:
- **Do** use `font-variant-numeric: tabular-nums` on every count, percentage, clock, coordinate, and table cell.
- **Do** pair dark `#15161a` frames exclusively with camera feeds, geometry calibration canvases, and CLI blocks so visual hierarchy stays anchored.
- **Do** separate adjacent items inside a panel using `1px solid` or `1px dashed` stone hairlines (`#e8e6e1`) instead of wrapping sub-items in nested cards.
- **Do** reuse the shared `1.75px` stroke SVG icon sprite (`/static/icons.svg`) at `15px–18px` optical sizes.

### Don't:
- **Don't** place uppercase kicker or eyebrow labels above `<h1>`, `<h2>`, or `<h3>` headings.
- **Don't** apply gradient text, zero-blur neobrutalist block shadows, or thick colored `border-left` stripes to panels or alerts.
- **Don't** use `--faint` (`#a8a49b`) for readable text or labels; use `--muted` (`#6b675f`) or darker to maintain ≥4.5:1 contrast on light stone and white surfaces.
- **Don't** animate `<img>` elements on hover or fabricate unverified traffic accuracy claims, cloud SLAs, or synthetic customer quotes.
