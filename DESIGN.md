# Design System — Finango (`finango`)

**Surface Mode:** Operate (Dense Financial Terminal)  
**Aesthetic World:** Warm Archival Paper & Patinated Bronze — Light Editorial Financial Desk (inspired by Financial Times × Stripe × Linear Light)

## Surface Hierarchy

| Token | Value | Usage |
| :--- | :--- | :--- |
| `--bg-dark` | `#f5f3ee` | Application canvas (warm archival paper, zero stark blue-white glare) |
| `--bg-surface` | `#ffffff` | Primary panels, navigation bar, data tables |
| `--bg-card` | `#ffffff` | Card containers (solid paper, zero decorative blur) |
| `--bg-card-hover` | `#faf8f4` | Interactive row / card hover state |
| `--bg-inset` | `#efece5` | Recessed metric wells, table headers, input fields |

## Borders & Elevation

- Elevation is declared **once** via 1px warm stone hairlines (`--border-color: #ddd8ce`, `--border-light: rgba(24, 23, 21, 0.08)`).
- Static panels use **no `box-shadow`**. Only floating overlays (tooltips, dropdowns, modals) carry soft paper depth shadows.
- **No one-sided colored stripes** (`border-left` / `border-top` accent bars) on rounded containers.
- Consistent radii: `8px` for panels/cards, `6px` for buttons/inputs/tabs, `4px` for compact data badges.

## Color & Semantics (90% Paper & Ink · 10% Accent)

- **Primary Accent:** `--accent-amber: #9a671f` (deep patinated bronze, hover `#845617`) — active tab, primary CTA, progress bars, focus ring.
- **Structural Tags:** Monochrome warm stone (`#e9e4da` bg / `#4a463f` text / `#d5cfc3` border) — **zero cyan, zero purple, zero rainbow badges**.
- **Positive / Bullish:** `--color-up: #1d7a4a` (editorial forest jade, tinted surface `rgba(29, 122, 74, 0.09)`).
- **Negative / Bearish:** `--color-down: #b83b3b` (editorial crimson, tinted surface `rgba(184, 59, 59, 0.09)`).
- **Text Hierarchy (WCAG AA+):**
  - Primary: `--text-main: #181715` (deep charcoal ink)
  - Secondary: `--text-muted: #57534c`
  - Tertiary / Captions: `--text-dim: #736d64`

## Typography & Browser Surfaces

- **Sans:** `'Inter', 'Noto Sans TC', system-ui, sans-serif`
- **Mono / Data:** `'JetBrains Mono', ui-monospace, monospace`
- All prices, percentages, volumes, order-book depths, scores, and table metrics enforce `font-variant-numeric: tabular-nums`.
- Custom `::selection` (amber tint), `caret-color: #e59500`, and crisp `2px solid #e59500` `:focus-visible` outline.

## Motion

- Fast state transitions only: `150ms cubic-bezier(0.2, 0, 0, 1)`.
- No decorative hover lifts (`translateY`) on tables/cards; hover communicates affordance through border and surface shift.
- Full `@media (prefers-reduced-motion: reduce)` support.

