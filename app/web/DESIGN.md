# AMASCA Console: design system

Frontend for the console API (`app/api`, served at `http://127.0.0.1:8765`).
Stack: React 18, TypeScript, Vite, Tailwind 3, shadcn/ui primitives (local, in `src/components/ui`),
Recharts, Framer Motion, Shiki (offline, fine-grained), lucide-react, React Router 6, TanStack Query 5.
Fonts are bundled (`@fontsource-variable/inter`, `@fontsource/jetbrains-mono`); the build contains no CDN or font URL.

```
npm install
npm run dev        # http://localhost:5173, proxies /api to 127.0.0.1:8765
npm run typecheck  # tsc --noEmit -p tsconfig.app.json
npm run build      # typecheck + vite build -> app/web/dist (served by the API with SPA fallback)
npm run preview
```

## Ground rules for every view

1. Every figure comes from the API. Never hard-code a count, score or result.
2. A value the API returns as `null` (and lists in `missing`) is shown with `<NotAvailable/>`: never as 0, "-", empty or negative.
3. Unknown / failed / timed-out / not tested / not testable / ranked-but-untested is never negative, safe, pass or green.
   UNCONFIRMED means "no violation established within the budget", not "safe".
4. A model score is a ranking prediction, never a verdict. Show it with `formatScore`, never with `VerdictBadge`.
5. Neutral wording: check sequence, reference trigger, actor, faulty / patched fixture.
6. Each data block ends with `<SourcesFootnote response={data}/>` so the files behind it are visible.

## Tokens

Defined as RGB triplets in `src/index.css` and mapped in `tailwind.config.ts` (opacity modifiers work: `bg-accent/10`).

| Token | Value | Tailwind | Use |
|---|---|---|---|
| bg | `#0B0F17` | `bg-bg` | page background |
| surface | `#111723` | `bg-surface` | cards, sidebar |
| surface-2 | `#161D2B` | `bg-surface-2` | inputs, table header, chips |
| surface-3 | `#1D2637` | `bg-surface-3` | hover, tooltips, active tab |
| border | `#232C3D` | `border-border` | default borders, grid lines |
| border-strong | `#323E54` | `border-border-strong` | controls, neutral badges |
| fg | `#E6EAF2` | `text-fg` | primary text |
| fg-muted | `#A0ACBE` | `text-fg-muted` | secondary text |
| fg-subtle | `#8693A7` | `text-fg-subtle` | captions, axis ticks (AA on all surfaces) |
| accent | `#2DD4BF` | `text-accent`, `bg-accent` | the ONE accent: active nav, CONFIRMED, primary buttons, chart marks |
| accent-strong | `#14B8A6` | `bg-accent-strong` | pressed / strong accent |
| accent-fg | `#04201C` | `text-accent-fg` | text on accent fills |
| unknown | `#F5B544` | `border-unknown` | amber, dashed: unknown / untested / failed / timeout / missing data only |
| unknown-fg | `#FBC96B` | `text-unknown-fg` | text for the unknown state |

There is no green and no "safe" colour. Amber is never used for decoration.

Spacing: Tailwind default 4 px unit, use multiples of 8 px (`2, 4, 6, 8` = 8, 16, 24, 32 px). Page padding 32 px, card padding 24 px, grid gaps 16 or 24 px.
Radius: cards `rounded-card` (12 px), controls `rounded-md` (8 px), small chips `rounded-sm` (6 px).
Layout: sidebar 248 px (`w-sidebar`, `pl-sidebar`), top bar 64 px, content max width 1600 px. `body` has `min-width: 1280px`; verified at 1366x768 and 1920x1080.

Type scale (Inter; JetBrains Mono for code, hashes, ids):

| Class | Size / line | Use |
|---|---|---|
| `text-xs` | 13 / 18 | eyebrow labels (`.eyebrow`), table headers, tick labels only |
| `text-sm` | 14 / 20 | secondary text, table cells |
| `text-base` | 15 / 24 | body (default) |
| `text-lg` | 17 / 26 | panel titles |
| `text-xl` / `text-2xl` | 20 / 24 | dialog titles, sub-headings |
| `text-title` | 30 / 38, 650 | page title (`PageHeader`) |
| `text-kpi` | 36 / 44, 650 | KPI values |

Helpers: `.eyebrow` (13 px uppercase tracked label), `.tabular` (tabular numerals). Focus: every interactive element shows a 2 px accent ring (`:focus-visible`).
Motion: only for the pipeline diagram flow, stage transitions and verdict reveal. `MotionConfig reducedMotion="user"` is set at the root and CSS disables animation under `prefers-reduced-motion`.

## Number formatting (`src/lib/format.ts`)

One style everywhere. All formatters return `"not available"` for null / undefined / NaN.

| Function | Example |
|---|---|
| `formatInt(811713)` | `811,713` (Intl en-US) |
| `formatNumber(n, digits)` | fixed decimals with grouping |
| `formatPct(0.1234)` | `12.3%` (`{ ratio: false }` for values already in percent) |
| `formatShare(part, total)` | percent of total, "not available" when total is 0 / missing |
| `formatMs(12300)` / `formatMs(64000)` | `12.3 s` / `1 min 4 s` (also `850 ms`, `1 h 2 min`) |
| `formatScore(0.41234)` | `0.412` (scores, PR-AUC) |
| `formatInterval([lo, hi])` | `0.412 to 0.588` |
| `formatDate(iso)` / `formatRelative(iso)` | `Dec 17, 2026, 14:05` / `3 h ago` |
| `truncateHash(h, head, tail)` | `0x12345678…abcdef` |
| `formatBytes(n)` | `1.2 MB` |

Units are always shown (KpiCard `unit`, axis/tooltip labels).

## Verdict semantics (`src/components/verdict.tsx`)

`describeVerdict({ verdict, execution_status, reason_code, testStatus })` returns `{ kind, label, explanation }`.

| Input | Label | Style |
|---|---|---|
| verdict `CONFIRMED` | Confirmed | accent fill, shield-check icon |
| verdict `UNCONFIRMED` | No violation established (`EVIDENCE_INCOMPLETE`: "Unconfirmed: evidence incomplete"; `EVIDENCE_CONTRADICTION`: "Unconfirmed: evidence contradictory") | neutral slate outline (never green) |
| verdict `VERIFIED_NEGATIVE_SCOPE` | Verified negative (scoped) | neutral outline on surface-2 |
| `TIMEOUT` / `TIME_BUDGET_EXCEEDED` | Unknown (timeout) | amber dashed |
| `BUILD_ERROR` / `COMPILATION_FAILED` | Unknown (build failed) | amber dashed |
| `INFRA_ERROR` / `ENVIRONMENT_FAILURE` | Unknown (environment failure) | amber dashed |
| `UNSUPPORTED` / `UNSUPPORTED_TARGET` | Not testable | amber dashed |
| `REJECTED` / `POLICY_REJECTED` | Unknown (policy rejected) | amber dashed |
| `NOT_TESTED` / `NOT_SCHEDULED` / testStatus ranked, untested | Not tested | amber dashed |
| anything else without a verdict | Unknown | amber dashed |

`reason_code` wins over `execution_status`, which wins over `testStatus`. Place `<VerdictLegend/>` near any table of outcomes.

## Components

Import from `@/components` (barrel) and `@/components/ui/*` (primitives).

Shell and layout
- `AppShell`: layout route (sidebar, top bar, `<Outlet/>`). Sidebar items come from `src/nav.ts`. Arrow keys / Home / End move between links; skip link to `#main`. The top bar shows the section, the subtitle slot and repo head + API state from `/api/health`.
- `PageHeader { title, description?, eyebrow?, actions?, subtitle?, children? }`: page title (30 px), sets `document.title` and the top bar subtitle.
- `useTopBar({ subtitle?, actions? }, deps)`: put content in the top bar from a custom layout.
- `Panel` / `Section { title?, description?, actions?, footer?, flush?, icon? }`: the card for every content block. `flush` removes body padding (tables, code).
- `KpiGrid { cols?: 3|4|5|6 }`: 2 columns at 1366 px, up to `cols` at 1920 px.

Data display
- `KpiCard { label, value, format?: "int"|"pct"|"score"|"ms"|fn, unit?, sub?, source?, missing?, loading?, icon?, emphasis? }`: null value shows "not available" (with missing paths in a tooltip), `source` shows the file path in a tooltip.
- `DataTable<T> { rows, columns: Column<T>[], getRowId, initialSort?, filter?, onRowClick?, selectedId?, loading?, empty?, maxHeight?, dense?, caption? }`.
  `Column<T> { id, header, accessor?, cell?, mono?, align?, sortable?, width?, className?, title? }`. Sticky header inside `maxHeight`; nulls always sort last; rows are keyboard-activatable when `onRowClick` is set.
- `VerdictBadge { verdict?, execution_status?, reason_code?, testStatus?, size?: "sm"|"md"|"lg", showReason?, noTooltip? }`, `VerdictLegend { compact? }`, `describeVerdict()`.
- `StatusPill { status, label?, tone?: "accent"|"neutral"|"unknown"|"active" }`: process state (stage running / ok / skipped / failed / timeout). Not a verdict.
- `HashChip { value, label?, head?, tail?, noCopy? }`, `CopyButton { value, label? }`.
- `CodeViewer { code, lang?: "solidity"|"json"|"diff"|"text", highlights?: { start, end, label?, active? }[], scrollToHighlight?, maxHeight?, filename?, startLine?, onLineClick? }`: Shiki tokens (loaded lazily, JS regex engine, `github-dark-default`), line numbers, accent left bar on highlighted ranges, scrolls to the active (or first) range.
- `JsonViewer { data, expandDepth?, rootLabel?, maxHeight?, copyable? }`: collapsible tree.
- `SourcesFootnote { response? | sources?, missing?, defaultOpen? }`: collapsible list of files read and files missing.
- `Markdown { source }`: renders pipeline-written markdown (report.md): headings, lists, pipe tables, fenced code, inline code / bold / italic / links, as React elements (no HTML injection).

States
- `SkeletonBlock { lines? | height? }`, `Skeleton` (ui).
- `EmptyState { title, description?, icon?, action?, compact? }`.
- `ErrorState { title?, error?, onRetry?, compact? }`: a failed request means unknown data, styled amber.
- `NotAvailable { missing?, label? }`: inline marker for absent values.
- `QueryBoundary { query, skeleton?, errorTitle?, isEmpty?, empty?, children: (data) => node }`: loading / error / empty / content for a TanStack query in one place.

Charts (`src/components/charts`, Recharts, single accent hue; baselines use neutral slate via `muted`)
- `BarChart { data: { label, value, muted?, note? }[], orientation?, height?, format?, valueLabel?, labelWidth? }`.
- `FunnelChart` (alias `FunnelBar`) `{ steps: { label, value, description?, missing? }[], format?, showShare? }`: horizontal funnel with share of the first step; null steps show "not available".
- `IntervalPlot { data: { label, mean, lo?, hi?, n?, muted? }[], domain?, height?, format?, valueLabel?, reference? }`: dot + 95% interval per arm.
- `chartColors`, `axisProps`, `gridProps`, `ChartTooltipBox` for custom charts.
Null values are left out of plots, never drawn as zero.

shadcn/ui primitives (`src/components/ui`): button, card, badge, table, tabs, tooltip (+ `SimpleTooltip`), dialog, sheet, select, input, textarea, skeleton, separator, scroll-area.

## API client (`src/lib/api.ts`)

Types for every endpoint in the contract plus `api.*` fetchers (`ApiError` on non-2xx). Hooks:
`useHealth, useOverview, useDataset, useModels, useAvailableModels, useVerification, useRuns, useRun(id), useRunSource(id), useRunAttempts(id), useManifest(id, attemptId), useRegistry(id), useReplay(id), useDemoContracts`;
mutations `useStartAudit()`, `useVerifyRegistry(id)`, `useValidateManifest(id)` (pass `attemptId` to `mutate`).
Helpers: `sourcePaths(r)` (string entries of `sources`), `provenanceSources(dataset)` (`sources_list`), `hasMissing(r)`; `useReportMd(id)` (text of report.md).

Streaming (`src/lib/stream.ts`, re-exported from `api.ts`)
- `useEventStream(runId)` -> `{ events, status: idle|connecting|open|done|error, error, done, close }` for `GET /api/audit/{id}/events`. A dropped stream before `done` is status `error`, never a result.
- `useReplayPlayer(events, { autoPlay? })` -> `{ visible, position, playing, speed, elapsedMs, totalMs, offsets, finished, play, pause, toggle, restart, setSpeed(1|2|4), seek(ms) }`. Plays recorded events at their original offsets (`offset_ms`, else the ISO `t`), scaled by speed. Feed it `useReplay(id).data?.events`; render `visible` with the same view as the live stream.

## Adding a page

1. Create `src/pages/MyPage.tsx` with a default export. Start with `<PageHeader title=... description=... />`.
2. Fetch with a hook from `@/lib/api` (add the type, fetcher, query key and hook there if the endpoint is new).
3. Wrap data blocks in `<Panel>`; use `QueryBoundary` (or the hook's `isPending` / `isError`) with `SkeletonBlock` and `ErrorState`.
4. Show numbers only through `format.ts`, outcomes only through `VerdictBadge`, absent values through `NotAvailable`, and end blocks with `SourcesFootnote`.
5. Register the route in `src/App.tsx` (lazy import + `page(<MyPage/>)`) and, if it belongs in the sidebar, add it to `NAV` in `src/nav.ts`.
6. Run `npm run typecheck` and `npm run build`; check at 1366x768 and 1920x1080.
