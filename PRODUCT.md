# Product — Finango (`finango`)

## Register

utility

## Users

Individual Taiwan and US equities traders and quantitative hobbyists working at desktop monitors during market hours (09:00–13:30 TST) and post-market review sessions (19:00+ TST). They scan high-volume movers, institutional chip flows, 110-sector capital tide tables, 5-depth order books, DCF valuation, and multi-factor buy/sell signals. They need dense, accurate numbers they can trust in two seconds — not marketing flair.

## Product Purpose

`Finango` (`finango`) is a unified local financial desk combining real-time Taiwan/US market quotes, 5-depth order books, institutional investor buy/sell rankings, 110-sector capital tide tables, Federal Reserve (FRED) macro indicators, quantitative strategy backtesting, multi-factor AI buy/sell decision guidance, and Gmail price alerts in one zero-friction local web application. Success is a trader diagnosing a stock's trend, entry/stop/target levels, and institutional flow in under 15 seconds.

## Brand Personality

Disciplined, quiet, institutional. The voice of a senior quantitative desk engineer — calm obsidian surfaces, sharp tabular numbers, one restrained amber accent, zero hype. Built to disappear behind the market data.

## Anti-references

- No cyberpunk or "AI SaaS" clichés: acid neon green (`#00ff88`), neon magenta (`#d200ff`), purple-to-blue gradients, glowing halos (`box-shadow: 0 0 12px`), or ambient radial spotlights behind the page.
- No decorative glassmorphism (`backdrop-filter: blur`) on static panels or cards.
- No one-sided colored accent bars (`border-left: 3px solid` / `border-top: 2px solid`) pasted onto rounded cards.
- No nested cards inside cards or ghost cards combining heavy drop shadows with 1px borders.
- No bouncy hover animations (`translateY`) on dense data tables or stat tiles.

## Design Principles

1. **Data is the interface.** Numbers use `tabular-nums` and align vertically across every table and order book.
2. **Elevation is declared once.** Panels use crisp 1px borders on stepped dark surfaces — never muddy shadows plus borders.
3. **One accent, strict semantics.** Restrained Bloomberg amber (`#e59500`) marks active controls and focus; green/red are reserved strictly for market direction and risk/reward states.
4. **Restraint over decoration.** Every pixel of chrome must help the trader compare, filter, or act faster.

## Accessibility & Inclusion

WCAG 2.2 AA contrast (≥ 4.5:1 for all body, label, and secondary text on dark surfaces). Visible keyboard focus rings (`:focus-visible`). Respects `prefers-reduced-motion`. Direction is never conveyed by color alone (always paired with `+`/`-` signs or explicit labels).

