# Fluentify design system

This is the implementation contract for the frontend. The overview screens are minimal: a pale canvas, white rounded cards, blue accents, quiet dividers, small tinted icon squares, four summary metric cards, a daily practice chart, an interactive practice donut and a row of practice panels, all from real stored data. Motion is limited to small, purposeful micro-interactions that honor prefers-reduced-motion (see §6, Motion and micro-interactions). The product is named Fluentify. The shell shows its logo (`public/logo.svg`), or only the speech-bubble mascot (`public/favicon.svg`) in the collapsed sidebar; there is no marketing tagline in the shell. Master logo files live in [`brand/`](../brand). Clickable things feel pressable (see §5, Pressable controls). The dashboard fills the available main area, with a small outer inset and breathing room between cards. Typography and actions stay compact and light.

The overview has no top header, global search box, profile bar, or Local practice tag. The previously removed Keep going sidebar promotion stays removed. Those exclusions take precedence over copying those parts of the screenshot. A dashboard page title is part of the requested dashboard content, not a global header.

## 1. Sources of truth

| Concern | Source | Rule |
| --- | --- | --- |
| Brand, typography, spacing, control appearance | `src/theme/designSystem.js` → `appTheme` | Applied by the root Ant Design ConfigProvider in `App.jsx` |
| Session chat | Root `appTheme`, same as dashboard | No nested font/component theme; use the same Poppins type scale and controls |
| Shell and chart geometry | `shellDimensions`, `chartDimensions`, `dashboardDimensions`, `chatDimensions` | Export named dimensions rather than scattering numbers across pages |
| Semantic icon styles | `semanticTone(token, tone)` | Maps primary, success, error, warning, purple and neutral to token foreground/background pairs |
| Chart colors | `chartPalette(token)` | Primary followed by Ant Design blue5/4/3/2; use the same ordered palette in chart sectors and legends |
| Responsive layout and scrolling | `src/index.css` | CSS handles geometry, wrapping and overflow; use Ant Design for controls and visual states |
| Layout CSS variables | ThemedApplication in `App.jsx` | Derive spacing from `theme.useToken()` and dimensions from the shared exports |
| Dashboard data | `GET /api/dashboard` via `src/features/dashboard/` | One request; the backend counts everything, `presentation.js` only formats. No sample or fixture data |
| Motion | `src/index.css` | Charts don't animate; the few CSS transitions sit behind a `prefers-reduced-motion` override |

All UI uses Ant Design: Layout, Flex, Row/Col, Typography, Card, Statistic, Avatar, Badge, Tag, Segmented, Button, Input, Select, Drawer, Menu, Modal, Alert, Skeleton, Spin and the App message API. Icons come from `@ant-design/icons`. Recharts owns chart rendering. Do not recreate controls or icons with CSS or custom SVG; the logo files are the only custom artwork, and navigation icons stay the outlined Ant Design set.

## 2. Color system

Set shared colors in the root theme. Components read the resolved tokens rather than inline hex values.

| Role | Token | Seed/value |
| --- | --- | --- |
| Primary actions, selected navigation, chart line | colorPrimary / colorInfo | #0066ff |
| Blue icon surface and selected navigation | colorPrimaryBg | #e8f2ff |
| Blue hover surface | colorPrimaryBgHover | #deebff |
| Positive change, good scores | colorSuccess | #05a86b |
| Positive icon surface | colorSuccessBg | #e8faf2 |
| Speaking metric accent and errors | colorError | #ef476f |
| Business lesson accent and streak | colorWarning | #f59a18 |
| Vocabulary and travel lesson accent | purple | #7c2bff |
| Headings, important values | colorText | #10132d |
| Body supporting text | colorTextSecondary | #52648b |
| Auxiliary/chart text | colorTextTertiary | #7182a6 |
| Page canvas | colorBgLayout | #f5f9fd |
| Cards and sidebar | colorBgContainer | #ffffff |
| Neutral icon/alternate fill | colorFillAlter | #f0f5fa |
| Card outlines and separators | colorBorder / colorBorderSecondary | #e7edf6 |

Ant Design derives semantic background palettes, hover/active colors, disabled colors, focus rings, and validation states. Use `Tag color="success"` or `color="processing"` for score/status chips. A positive trend includes an arrow and percentage, so it does not depend on color alone. Category names and percentages accompany every donut sector.

## 3. Typography

Overview pages use bundled Poppins Latin weights 400, 500 and 600. `main.jsx` imports Fontsource CSS, avoiding a runtime font CDN dependency. Keep the font license at `public/fonts/poppins-LICENSE.txt`.

| Use | Token / implementation | Size / weight |
| --- | --- | --- |
| Page title | Typography.Title level 1 | 24px / 500 |
| Large section value / donut center | fontSizeHeading2 | 22px / 500 |
| Secondary heading | fontSizeHeading3 | 18px / 500 |
| Heading level 4 | fontSizeHeading4 | 16px / 500 |
| Compact dashboard panel heading | Typography.Title level 4 + fontSizeLG | 14px / 500 |
| Standard text and controls | fontSize | 13px / 400 |
| Card labels, list titles, metadata, trends, legends, chart ticks | fontSizeSM | 12px / 400 or 500 |
| Metric value | Statistic.contentFontSize | 24px / 500 |
| Metric suffix, such as / 100 | Typography.Text + fontSize | 13px / 400, secondary |
| Buttons, including New session and View all | Button.fontWeight + fontSize/fontSizeSM | 13px default / 12px small, weight 500 |
| Session chat | Root fontFamily / appTheme | Poppins, same 13px body and 12px metadata as dashboard |

The shared strong weight is 500, so hierarchy comes from size, alignment and color rather than heavy bold text. Buttons use weight 500. Explicit fontSizeSM 12px preserves legible metadata even though the base font is 13px.

Use Typography components for text and semantic headings. Compact list titles wrap rather than truncate. Reset page/panel heading margins through the layout-only `.page-title` class. Do not use zoom/transforms to shrink a page, and do not reduce font sizes below 12px to fit information.

## 4. Spacing, shapes and surfaces

The base unit is 4px. Shared spacing values are defined in `appTheme.token`.

| Token | Value | Typical use |
| --- | --- | --- |
| marginXXS / paddingXXS | 4px (derived) | Tight label/value grouping |
| marginXS / paddingXS | 8px (derived) | Small row padding, compact gaps |
| marginSM / paddingSM | 12px | Phone outer inset, internal panel groups |
| margin / padding | 16px | Dashboard outer inset, card body, gutters and section gaps |
| marginLG / paddingLG | 20px | Branding inset and larger content groups |
| marginXL / paddingXL | 24px | Larger layout groups; overview page inset uses padding instead |

Use Flex gaps and Row gutters. The dashboard uses 16px between sections and cards (increased from 12px), 16px inside cards, and a 16px outer inset (12px on phones). It consumes the full available main-column width; there is no maximum-width cap or centered side gutter on this page. Sessions uses the same full-width layout and 16px inset, reduced to 12px on phones. Keep the outer frame tight while letting individual cards breathe.

- Radii: borderRadiusSM 6px, borderRadius 8px, borderRadiusLG 12px.
- Surfaces: white cards on the pale canvas, a quiet 1px outline. Chart areas use a vertical primary gradient from 22% to 0% opacity (an SVG `linearGradient` inside the chart is allowed); there are no other decorative gradients.
- Shadows: root boxShadow is `0 4px 20px rgba(30, 65, 110, 0.04)`; boxShadowSecondary is `0 2px 12px rgba(30, 65, 110, 0.03)`. The only added shadow is Ant Design's `--ant-box-shadow-tertiary` on metric-card hover; chart tooltips use boxShadowSecondary.
- Avatars: metric cards use 28px rounded squares (8px radius, 13px icon) tinted with `semanticTone`; the sidebar brand is the logo image (44px high, 36px mascot when collapsed), set in `OverviewLayout`; Sessions table rows use a 32px neutral square (colorTextSecondary on colorFillAlter).
- Tags: use `variant="filled"` (borderless) for trends, counts and score deltas. Status uses Ant Badge dots instead of Tags.
- Numbers: metric values, chart headlines, legends and table numbers use `font-variant-numeric: tabular-nums` so they don't shift while sorting or updating.
- Controls: small/default/large heights are 28/32/44px. Use large inputs for primary mobile text entry. Ant Design owns disabled, focus, hover, loading and error presentation.

## 5. Root component theme

| Component | Shared settings |
| --- | --- |
| Layout | Pale body and white sidebar; no global top header on overview or session chat |
| Menu | 40px items, 4px vertical/4px horizontal item margins, 10px inline padding, 13px text, 8px item radius, 16px outlined icons in both expanded and collapsed sidebars, 8px icon-to-label gap, no active border bar |
| Card | 16px body padding, 44px default header, 14px default header font |
| Statistic | 24px content, 13px title; weight 500 from the shared strong token |
| Table | Middle size through DataTable: 12px block / 16px inline cell padding; white header with muted labels and no column dividers, pale hover, primary-tinted selected rows, shared border color |
| Button | 500 weight, 13px default text, 32px default height, 8/10/12px radius (small/default/large), pale blue-grey default border, Ant Design shadows off (see Pressable controls) |

Elevation tokens, tinted with the text color: `boxShadow` (Modal, Drawer, Message), `boxShadowSecondary` (every popup: Select, Dropdown, DatePicker, Popover, Popconfirm, Tooltip) and `boxShadowTertiary` (subtle surfaces). Input, InputNumber, DatePicker and Select share one 3px focus ring (primary at 12%) and a primary hover border. Select options are 32px, selected options use colorPrimaryBg with primary 500 text, and the hovered option uses colorFillAlter. Segmented uses a pale track with a white selected item. Tags default to `variant="filled"` with no trailing margin through `componentDefaults` on the root ConfigProvider, so don't repeat those props. Square Avatars already use `borderRadius`. Put new shared component styling in `appTheme.components` or `componentDefaults`, not in inline styles. For small supporting text (metadata, captions, hints) use `components/Caption.jsx`: Typography.Text, secondary, 12px by default, accepting any Typography.Text props (`type`, `strong`, `italic`, extra `style`).

Dashboard cards use `PanelHeading` inside their bodies instead of Card's divided title bar. This matches the reference's uninterrupted card surface. Do not use CSS overrides to redraw Ant Design controls, apart from the shared pressable styles below.

### Pressable controls

The learning feel comes from one shared rule: **a solid bottom edge means “you can click this”**, and pressing sinks the control into its edge. Depths and the neutral edge color are `pressable` in `designSystem.js`; `App.jsx` publishes them and the token-derived edge colors as CSS variables on the root element, so drawers and modals get them too. The styles live at the end of `index.css`. Don't restyle individual buttons.

| Element | Treatment |
| --- | --- |
| Solid, outlined, dashed and filled buttons | 3px edge (2px when small): darker primary under primary buttons, soft red under outlined danger, neutral otherwise. Pressing moves the button down by the edge depth |
| Text and link buttons | Flat and unchanged |
| Disabled buttons | Flat, no edge |
| Clickable (hoverable) cards | 3px edge; hover lifts 2px with a primary-tinted border and edge; press sinks, unless a button inside the card is what's pressed |
| Other bordered cards | 2px bottom border only. They never lift or sink |
| Sidebar menu | The selected item has a primary-tinted border and 2px edge; items sink 2px when pressed |
| Segmented | The selected choice has a 2px neutral edge |

### Settings

One page with a section menu: Profile & learning, API keys, AI model, and Voice & speech (`?section=` keeps the choice in the address). From md the menu is a vertical Ant Menu in a card beside the settings (200px, sticky), with thin outlined icons and the same raised selected item as the sidebar; below md it is a block Segmented above them. Content uses `SettingsGroup` and `SettingsRow`; the layout is 920px at most.

API keys are password inputs with their own Save button. A saved key shows only as “Saved …1234” and can be replaced or removed (with a confirmation); never show or store a full key in the browser. Cloud providers stay disabled until their key exists. A warning at the top names any provider in use without a key. Model and provider choices save immediately.

Each speech card ends with “What each option needs” (`SetupGuide`): a small Collapse with one panel per provider, a status Tag (Ready, Needs setup, Not supported here, Not checked) and “In use” on the current one. Steps use a success check, a warning mark or an info mark for things the app can't check, and each unfinished step shows a copyable command or an Add API key button. The chosen option opens by itself while it still needs something. Keep the requirements in `features/settings/speechSetup.js`.

## 6. Dashboard composition

The page uses Flex for its vertical stack and Ant Design Row/Col for grids.

1. Page heading: Dashboard, “Welcome back, <full name from Settings>” (just “Welcome back” without a name), and the learner's local date. There is no Preview data tag and no New session button here; New session lives in the sidebar.
2. Four MetricCards: Your level (CEFR code from the latest completed report, its band name as the suffix, the change since the previous report as the trend); Last 7 days (practice time, trend vs the 7 days before, streak in the caption); Lessons mastered (of lessons finished, reviews due in the caption); Credits. The top row is a small tinted icon square plus muted label. Below it, the value sits on the left with the trend Tag on the right of the same line (success with an up arrow; default with a down arrow or a dash when lower or unchanged), then the caption. There are no sparklines. Suffixes remain smaller and lighter. MetricCard is shared with Sessions, which passes no trend.
   The fourth MetricCard, Credits (`DashboardCreditsCard`, OpenRouter usage, success-tinted wallet icon), shows the remaining credit for the configured API key as “0.53 USD” (two decimals, “USD” as the suffix, never a $ sign) with the caption “0.97 USD used”. Credits come with the rest of the dashboard; when OpenRouter fails only this card shows “—”, the caption “Credits are unavailable” and a small text Retry icon button (with a tooltip) that reloads the dashboard. There is no separate credits panel.
   The four cards use 16px gutters: one per row on phones, two per row from sm, and all four in a single row from lg (992px). There is no Total Sessions card. Never split them into uneven rows on desktop.
3. Chart row: Practice activity spans 15/24 columns and Practice mix 9/24 at xl and above. Below xl they stack. One Segmented control on Practice activity switches both between 4 and 8 weeks.
4. Panel row: Today (daily-goal ring, streak and today's plan slots or due reviews, reusing the study plan's `SlotRow`) at 14/24, beside a column with Skills (the latest report's five skills with level tags and score bars) above Vocabulary (saved, practising, added this month vs last) at 10/24, from xl. Below xl they stack.
5. Every panel has an empty state with the next step (generate a report, build a study plan, add vocabulary) instead of zeros or sample data.
6. There are no Focus areas or Recent sessions panels; recurring mistakes live on Memory and sessions on Sessions. Don't reintroduce them unless asked.

### Chart specifications

- Practice activity: a headline row (total time and `on N of M days`) above a 180px plot of daily minutes, stacked Conversations / Lessons / Reviews in `chartPalette` order with a 3px top radius. Only horizontal dashed grid lines (4 4) are shown, and the date axis hides overlapping ticks. The tooltip cursor is a fill-quaternary band, and the tooltip is a compact Ant Card with the date, the day's total and each non-zero kind. With no practice in the period both charts show an Empty state instead.
- Donuts: 180px on desktop, 138px on phones. 76% inner and 100% outer radius, 2° padding angle, 4px corner radius, no stroke, clockwise from the top. The center shows the total (e.g. 2h 5m / Total practice) until a sector or legend row is hovered or focused; it then shows that item's percentage and name, and the other sectors fade to 25% opacity. Legend rows are focusable, use 8px square swatches, get a fill-quaternary hover background, and dim to 45% when another item is active. The donut has no Recharts tooltip because the center label replaces it.
- ResponsiveContainer measures width; parents give a definite height. Recharts accessibilityLayer stays on, and charts carry aria-labels that describe what they show.
- Charts are lazy-loaded from `PracticeCharts.jsx`; Sessions and practice never download Recharts.

### Motion and micro-interactions

Overview screens are deliberately still: no entrance animations, count-up or chart draw animations, and no lift on cards that can't be clicked (`isAnimationActive={false}` on every chart). The only allowed motion is below. CSS transitions are disabled under `prefers-reduced-motion`.

| Interaction | Spec |
| --- | --- |
| Pressable controls | An 80ms press and release; clickable cards lift on hover |
| Donut and legend | Linked hover/focus highlight with a 0.2s opacity transition |
| Table rows | Clickable rows (resumable sessions, vocabulary items) use the table's row hover background, a pointer cursor and a primary focus outline |
| Status | The In progress Badge uses Ant Design's built-in processing pulse |
| Performance placeholder | Before the first score, Live Performance shows the three metric rows (icons, empty bars) and “—” at 60% opacity, above plain secondary text reading “Keep talking — scores after 5 messages”, a tabular `n / 5` count and full-width 5-step Progress. Once 5 messages arrive it reads “Scoring your recent messages…” with a small Spin |
| Performance scores | Card titled “Live Performance” with a header status Badge: green pulsing “Session active” while the microphone is on, otherwise grey “Not listening”. One row per metric: a 32px round tinted icon (Grammar: success with SafetyCertificate, Vocabulary: purple with Read, Fluency: primary with Sound), the 76px name, an 8px line Progress in the metric's own color on colorFillSecondary, and, on the same line at the right, the strong score as a percent (“—” before a score) followed 4px later by a compact 12px change label, left-aligned in a fixed-width slot (“(↓17)” in error colour, “(↑8)” in success, “(±0)” as a caption, empty when there is no earlier score), so rows stay one line high and every bar keeps the same length. Each row is a full-width text Button that opens the details Modal. A 12px caption below reads “Based on your last N messages · updates every M”. | — |
| Practice time | Untitled Card with 16px padding in three rows. (1) A 24px round tinted clock Avatar (primary, success while live) with strong “Practice time”, and a status Tag at the right: green with a pulsing Badge “Live” while the microphone is on, default “Paused” otherwise. (2) The time as strong 22px tabular `m:ss` (formatActiveTime), with a Caption at the right: “N min to your 10 min goal”, or “Goal reached — nice work!”. (3) A 6px line Progress toward the 10-minute session goal (PRACTICE_GOAL_MINUTES, display only, not saved), primary until reached, then success. | — |
| Performance details Modal | Centered, 480px wide, body capped at min(60vh, 520px) and scrolling with a thin scrollbar. It shows the large score “/ 100” with the change label and the same score bar, the summary as secondary text, a plain left Divider “N to improve”, then one small Card per mistake: a red filled cross with the struck-through secondary original, a green filled check with the strong better version, and the reason as a Caption aligned under the text. | — |
| Scrollbars | Chat history, lesson panels and the sidebar use thin scrollbars with a transparent track. The thumb is hidden at rest and shows in `--ant-color-fill` while the area is hovered. Safari falls back to an 8px rounded `::-webkit-scrollbar` thumb |

Don't add looping or attention-seeking animation.

## 7. Navigation and responsiveness

Use Ant Design's breakpoints: xs under 576px, sm 576px, md 768px, lg 992px, xl 1200px. Layout CSS has additional narrow-phone adjustments where needed.

| Element | Wide screen | Tablet / phone |
| --- | --- | --- |
| Overview sidebar | 216px on dashboard and Sessions: brand row (32px tinted square plus name), full-width primary New session button, Dashboard, Sessions, Vocabulary and Settings, then a “Coming soon” group (Lessons, disabled) | 64px rail below lg; absent below sm |
| Practice chat sidebar | The same `AppSidebar` as the overview pages, always collapsed to the 64px rail (brand, New session, full navigation including Settings) with Sessions selected | Absent below sm |
| Navigation | Dashboard, Sessions, Vocabulary and Settings routes; Lessons visibly disabled with a “coming soon” title | Bottom bar below content with the Dashboard/Sessions/Vocabulary/Settings menu and an icon-only New session button |
| Dashboard content | Full main-column width, no maximum width, 16px inset on all sides, 16px card/section gaps | 12px inset at 640px and below; gaps remain 16px |
| Sessions content | Full main-column width, no maximum-width cap, 16px inset; table fills its card without side padding | 12px inset at 640px and below; table scrolls internally |
| Session chat | Preserve the lesson workspace: compact icon rail, lesson header, chat/voice composer, and four learning panels; 2:1 columns, 16px outer inset/gap | Below 992px stack conversation and learning panels; 12px inset/gap on phones, with 44px composer controls |
| Metrics | Four at xl | Two at sm; one per row on phones, preserving readable labels and suffixes |
| Charts | 14:10 at xl | Stacked below xl; donut reduced on phones; at under 375px the donut and legend stack |
| Page actions | Only the dashboard date sits beside the heading | Wraps below the heading |

CSS must keep min-width: 0 on flexible text/chart columns and overflow-wrap: anywhere on titles. Keep horizontal overflow inside the Sessions table, never on the page. Do not set fixed card heights that clip wrapped content.

## 8. Other screens

### Sessions list

Sessions follows the dashboard's full-width layout, 16px section/card gaps, 13px Poppins body, 12px metadata, 500 strong text and 400 button weight. The header has only the title and description; New session is in the sidebar. SessionMetrics shows three cards (Recent sessions, Completed, This week) using the shared MetricCard, three across from sm and stacked on phones, with 16px gutters. Don't show message counts.

The table card has zero body padding. There is no centered maximum-width wrapper or additional side gutter around the table. Preserve normal cell padding for readable column alignment. Only the compact filter toolbar above it has a 16px inset.

The toolbar includes Saved conversations, a visible filtered-result count in a filled Tag, title/ID search, status and date filters, and Clear filters when needed. Desktop controls use the 32px default height. Phone controls use 44px large size, wrap and fill the available width.

The table uses the middle Ant Design size, quiet separators and the shared pale header. Conversation cells hold a 32px neutral avatar, the title and a secondary short ID (`#` plus the first 8 characters, matching ID search). Date and time sit on one line (`Oct 13, 2026 · 5:04 PM`, with the time secondary). There is no Messages column (message count isn't a useful measure). Duration is a left-aligned tabular number; an unrecorded duration shows a secondary em dash instead of the text “Not recorded”. Status is a Badge dot (processing for In progress, success for Completed). There is no action column or Resume button: an in-progress row is itself the link (pointer cursor, focusable, Enter opens it, `aria-label` “Resume <title>”, primary focus outline). Completed rows aren't interactive.

Sorting, filters and pagination operate on the latest 50 real backend records, using DataTable in client mode. Pagination stays inside the card, with aligned 16px horizontal inset. Empty states use Ant Empty; errors remain visible. Keep horizontal scrolling inside the table instead of widening the page. The footer states the returned-data window and completed-transcript limitation.

### Data tables

Every overview table uses `components/data/DataTable.jsx`, modelled on the vocabulary reference:

- Toolbar on the page canvas, above the table and outside any card, shared by Sessions and Vocabulary. Every control has the same height: middle on desktop, large (44px) on phones. A search Input (`.data-table-search`) grows from 280px up to 360px and fills the row on phones. A single-choice filter uses one Segmented control (it scrolls sideways on phones), never a row of separate pill chips. Secondary filters and sort sit at the right (`.data-table-toolbar-end`). Put rarely used filters in one default-shape “Filters” Button with a Popover and a Badge counting active filters, not in a row of Selects. Sessions: search, a status Segmented (All, In progress, Completed), then at the right Clear filters (only while filtering) and the date RangePicker. Vocabulary: search, a type Segmented, then at the right Filters and the sort Select.
- The table sits alone in a white zero-padding Card: no card title. The theme gives a white header with muted labels and no column dividers, 12px/16px cell padding, a pale row hover and a primary-tinted selected row.
- Cells: strong primary term, plain meaning, pill Tags (`borderRadius: controlHeight`, 12px inline padding) in Ant Design preset colors, secondary dates and a horizontal Ellipsis menu for row actions. Keep rows to one or two lines; extra detail belongs in the edit modal.
- Pagination sits inside the card with a 16px inline inset and a `from–to of total <noun>` summary. Server mode (pass `pagination.total` and `sort`, mark sortable columns with `sortKey`) keeps page and sort in the URL and maps to the API's `page`, `page_size`, `sort_by` and `order`. Client mode (`pagination.pageSize` only) lets Ant Design page and sort the given rows with each column's own `sorter`.
- Optional selection adds a 48px checkbox column (`Select <rowName>`) and, while rows are selected, a primary-tinted bulk bar across the top of the card with the count, the page's actions and Clear selection. Selection is kept across pages.
- Clickable rows (`onRowClick`) get a pointer cursor, a primary focus outline, Enter to activate and an accessible `rowLabel`. Clicks on controls inside a row never trigger it.
- Pin the first and action columns only from md (768px) up; on phones the whole table scrolls inside its card.
- Dashboard, Sessions and Vocabulary all use the same `MetricCard`: a 28px square tinted icon with a 12px label (and an optional `extra` action such as Retry) on top, the value with an optional trend Tag at the right of its line, and a 12px caption. There is no alternate layout; never add a page-specific metric card style.

### Vocabulary

Route `/vocabulary`, in the overview layout with Vocabulary selected in the sidebar. Full width, 16px inset (12px on phones).

1. PageHeader “Vocabulary” with one primary “Add vocabulary” action.
2. Four MetricCards from `GET /api/vocabulary/stats`: Total words, Practicing, Advanced (C1–C2, with its share of the list) and Added this week. No trend tags, because there is no history to compare with.
3. DataTable “Your vocabulary” (server mode, 25 per page):
   - Toolbar: every control shares one height (middle on desktop, large on phones). Search over terms, meanings and synonyms (300ms debounce, up to 360px wide, full width on phones); a single type Segmented control (All, Words, Phrasal verbs, Phrases, Idioms) that scrolls sideways on phones instead of separate pill chips; a default-shape Filters button opening a popover (category, level, practice status, Clear all filters) with an active-count Badge; and a sort Select (Newest/Oldest first, A–Z, Z–A, Hardest/Easiest first). All filters, sort and page live in the URL (`q`, `type`, `category`, `level`, `status`, `sort`, `order`, `page`).
   - Columns: Word / Phrase (strong term with a primary Pronounce button that plays the tutor voice through `/api/voice/speak`; sortable, pinned left); Meaning; Part of Speech (pill Tag: part of speech for words, otherwise the item type); Example (the item highlighted in primary, allowing common endings); Practice (small optimistic Switch); and a pinned-right “…” Dropdown with Edit, Practice / Stop practicing and Archive (confirmed in a Modal). Synonyms, category and level are shown in the edit modal, not in the row; level is still available as a filter and sort.
   - Bulk actions on selected rows: Practice, Stop practicing and Archive (confirmed) through `POST /api/vocabulary/bulk`.
4. No charts below the table: the Words by Level and Vocabulary by Category panels were removed. The four summary cards above the table are the only stats on this page; the table has no Added column (Newest/Oldest first sorting stays in the sort control).

The reference's Mastery, Last reviewed and Review Queue are intentionally absent until the app records reviews; don't show placeholder numbers for them.

- Add/edit modal: “Word or phrase” input joined to a “Get definition” button (“Regenerate” when editing); pressing Enter in add mode does the same. The generated draft fills Type, Part of speech (words only), Definition (max 300), Example, Category, Level and up to three similar words with notes, all editable. An unrecognized term shows a warning and fills nothing. “Practice in sessions” defaults to on. A duplicate shows an error on the term field.
- Definitions come from `POST /api/vocabulary/define`, using `backend/prompts/vocabulary.md`.

### Session chat

Preserve the established lesson-and-chat composition when refining this page. A request to make it compact means smaller typography, controls, gaps and insets within this layout; it does not authorize replacing it with a plain centered chat card or removing the lesson panels.

PracticeLayout uses the same root appTheme as the dashboard: Poppins, 13px body, 12px supporting text, 500 strong weight and 400 button weight. Desktop navigation reuses `AppSidebar` from OverviewLayout, always collapsed to the 64px rail with Sessions selected. The Sessions list keeps the expanded overview sidebar while this conversation detail stays compact. Never build a separate sidebar for the chat. The global top header, search box and profile bar remain omitted.

- Workspace: desktop 2:1 grid with 16px outer spacing and gutters. The left column has a compact lesson header and a conversation card; the right has Lesson Progress, Target Phrases, Key Vocabulary and Performance This Session. Below 1200px use 1.65:1 columns and suppress optional phrase examples/word types; below 992px stack the columns. Phones use 12px insets/gaps. Never clip essential controls or remove the panels just to fit a narrow viewport.
- Lesson header: preserve the reference lesson illustration, title, description, target-phrase chips, Preview/Practice notice and existing lesson-navigation affordance. Use 48px illustration, 18px heading, 12px description, 16px Card body padding and token-based chip insets. Back to sessions and New conversation remain accessible as compact icon actions beside the lesson title, outside the composer. Lesson navigation still explains that the library is not connected.
- Conversation: history scrolls independently inside the left card; composer remains visible. Preserve alternating tutor/learner alignment, highlighted target phrases and rounded bubbles. Both tutor and learner messages show only bubbles, with no participant labels or empty label rows. Tutor replies align left and learner messages align right. Do not show participant avatars, timestamps or voice-message badges in preview or live messages; the typing indicator has no avatar either. Only learner messages have a bubble: colorPrimaryBg, 12px block / 16px inline padding, no shadow, a 12px radius with the bottom-right corner tightened to 4px, up to 82% of the column (max 680px). Mira's generated replies have no bubble, background or padding: plain text on the card, left aligned, up to 760px wide. All message text uses `chatText` from the design system (15px, 1.6 line height) in colorText. Text wraps and preserves line breaks. Audio replay controls remain available below audio-bearing replies.
- Teaching cards: a tutor reply can contain up to two visual cards between its paragraphs (`TeachingCard.jsx`), rendered in reading order with a 12px gap; replies without cards stay plain text. A reply with cards uses the full conversation width (its paragraphs keep a 760px line length) and each card is a full-width, compact outlined small Ant Card (8px block / 12px inline padding, text wraps) with a role="group" label. The header is a 22px round tinted Avatar icon and a 12px strong coloured label: Correction (warning, edit icon; “Corrections · N” for several), Another way to say it (neutral, swap icon), Vocabulary (purple, book icon), Grammar pattern (primary, bulb icon), Pronunciation (purple, sound icon) and Your turn (success, aim icon). Card text is 14px. A correction card lists up to four fixes from the learner's last message, split by hairline Dividers. Each fix is a pair, side by side from md (768px) and stacked below: a red CloseCircleFilled (“You said”) with the changed words struck through on the error tint, and a green CheckCircleFilled (“Better”) with them strong on the success tint, so the difference never relies on colour alone. Adjacent changed words form one highlighted phrase. Its optional reason is a Caption below. Alternatives use the same pair (original secondary, alternative strong) and never use right/wrong styling. Vocabulary reads “**term** — meaning”, Grammar shows the pattern as code beside the rule, Pronunciation shows the word and the cue (a Tooltip notes cues are approximate), and Your turn shows the instruction. Every description (reason, explanation, example, tip, hint) is optional and shown only when the tutor sends one; there is no fixed boilerplate text. All card text is plain model text (never HTML); cards appear and hide together with the reply text, and the replay button still plays only the spoken text. The tutor is prompted (`backend/prompts/visual_cards.md`) to prefer cards over spoken explanations, putting all clear errors from the learner's last message in one correction card. Stored replies with the older single-fix correction are read as a one-item list.
- Composer: preserve the pill-shaped voice composer, centered microphone and crisp vector waveform bars. Send belongs inside the text-entry box, not in the voice row. The left plus button (`ComposerMenu`, “Message and audio options”) opens a small Dropdown menu: Type a message, Microphone (a submenu of browser-listed devices) and Tutor speed (0.5×–1.5×), with the current value at the right of each entry; its tooltip hides while the menu is open. Type a message reveals a compact Ant Card containing a borderless TextArea and a circular primary Send button at the right. While the field is open the plus becomes Close and hides it without clearing its draft. Microphone and speed are remembered in the browser for later sessions. Below the menu entries, `MicGainControl` shows “Mic gain” with its value (and Reset when changed), a plain Slider (0.5×–3×, no marks), and a 24-step Ant Progress level meter: green for speech, amber near the top, red where it would clip. Bars rise with the voice and fall back gently. One caption gives the advice (Too quiet / Good level / Too loud), coloured to match. During a conversation the meter follows the live microphone; otherwise a small Test button opens the chosen microphone only for the meter (nothing is recorded or sent), with Stop, and it closes with the menu. A new microphone reopens a live conversation on that device straight away, but only while listening: during a reply or with speech waiting to send, the entry is disabled and reads “After reply”. A new speed is sent to the backend (`preferences.update`, also in `session.start`) and applies from the next reply. The field receives focus at the end of the draft; the toggle exposes aria-expanded and aria-controls. Back and New conversation belong in the lesson header, outside this composer. Composer buttons use Ant Design circle shape with matching width and height: 32×32px plus/send controls and a 40×40px microphone on desktop; all three are 44×44px on phones. Use middle size for desktop secondary buttons and large for phones: do not combine a large button’s 44px minimum width with an explicit 32px height. Disable flex shrinking. Microphone dimensions come from chatDimensions.microphone and have a matching minimum width. Plus/send glyphs use 16px sizing; the microphone glyph uses fontSizeHeading3 (18px), making the outlined icon smaller and lighter with more space inside its circle. VoiceWaveform renders native SVG lines in matching 160×32px areas; never crop the waveform from a screenshot or use a raster image. SVG strokes use colorPrimary and round line caps. The waveforms use a 4px gap to the microphone and fill their viewports without aspect-ratio letterboxing, keeping the visible bars close to the button. A three-column layout reserves equal edge space so the microphone remains centered after removing Send from the voice row. Hide waveforms on phones. The requested waveform is an explicit exception to the general prohibition on custom SVG artwork. The text-entry Card uses colorFillAlter, 8px body padding, a token-colored focus-within outline, 13px text, and a one-to-four-line TextArea. Send sits inside the same surface at the lower right, retains a circular shape, and is disabled for blank drafts or unavailable states. The text field flexes without overlapping Send, including on phones. Enter sends, Shift+Enter inserts a newline, composition input is preserved and the limit remains 2000 characters.
- Learning panels: Performance This Session and Key Vocabulary. Use the root 14px Card titles, 12px supporting text, 12px panel spacing, compact Progress and 18px performance values.
- Key Vocabulary shows the learner's real active vocabulary (up to 6, most recently changed first) from `useActiveVocabulary`, reloaded when the tab becomes visible again. Each row stacks the term (strong) and its part of speech or type (secondary) over a 12px secondary definition; rows wrap. The header link reads “Manage”, or “View all N” when there are more, and opens `/vocabulary?status=active`. Loading uses a 3-row Skeleton, errors show a warning Alert, and the empty state invites the learner to add vocabulary. There is no sample list and no audio button.
- Preview: before starting, the supplied lesson transcript, progress and scores are explicitly labeled reference content. Starting voice or sending text replaces the sample transcript, clears sample scores, and counts target phrases only from actual learner messages. Sample data never enters the tutor context or persisted session history.
- Micro-interaction: the microphone gently scales to 92% while pressed and gains a pale primary ring while listening. Vector bars animate with a subtle stagger while the microphone starts or listens, and stay still when muted, stopped, processing or playing a reply. This indicates voice state, not measured sound amplitude. Honor prefers-reduced-motion by disabling the press scaling and bar animation. The requested microphone feedback is an explicit exception to the general prohibition on decorative animation.
- Disconnects: when the server closes an idle voice socket (60s without client messages) without a recorded failure, do not show a separate reconnect Alert or button. The microphone and Send reconnect through the normal connection path. Red error Alerts are only for real failures (backend unreachable, version mismatch, session.error).
- State: preserve visible Alert errors and Spin during connection/startup/reply. During recording the microphone mute/unmute control remains available and affects input only.
- Voice controls: before a conversation, the centre button is the primary microphone (“Start conversation”) and the right slot is empty. During a conversation the centre button becomes the mute toggle: primary with a mic icon and a pale primary halo while listening, default with a muted-mic icon when muted (Tooltip “Mute”/“Unmute”). End conversation is a separate danger circle button in the right slot of the composer grid (filled phone icon rotated 225° as a hang-up), with a Tooltip. There is no separate Mute button in the status row. When muted, both waveforms turn colorTextQuaternary and stop animating. From the moment a message is sent until Mira's reply ends (transcribing, thinking, speaking and the short echo tail) the microphone really ignores input, and it is shown the same way without changing the learner's own mute: default button with the muted-mic icon, grey still waveforms, no halo, Tooltip “Muted while Mira replies” and the status “Muted while Mira replies — back on when she finishes.” Speech in that window is ignored, not queued. It returns to the primary listening look by itself when she finishes, unless the learner muted it themselves; pressing it in that state mutes for real. The learner's own Mute is never changed automatically; the reply hold above is separate and lifts by itself.
- Speaking timer: a centred secondary `mm:ss` (14px, tabular) above the composer times the message being spoken. It appears when the learner's speech is confirmed (not on noise), keeps running through pauses and the send countdown, and resets and hides as soon as the message is sent or cancelled. It stays hidden while Mira thinks or speaks, until the learner speaks again.
- Send countdown: after the learner stops speaking (800ms detector end-of-speech window), a 5s thinking countdown runs before the turn is sent. Send (or the S key, when focus is not in a field, button or link) skips it; Enter does nothing here. There is no separate confirmation panel: the countdown is a circle Progress ring (4px, colorPrimary on colorFillSecondary) drawn around the centre button in place of its halo, and the status line reads “Keep talking to add more.” Beside it sit three small plain buttons: Pause/Resume, primary Send and text Cancel, with their shortcuts (P, S, Esc) in tooltips rather than on the buttons. Pause freezes the ring in colorTextQuaternary and holds the speech (“Paused — send when you are ready, or keep talking.”); noise can't end a pause, but confirmed speech adds to the message and restarts the countdown. Speaking during the countdown always continues the same turn.
- Voice: automatic reply playback and per-message Play reply/Stop audio remain enabled, including the manual browser-autoplay fallback. Do not add a voice-replies toggle. New conversation resets the old connection only after successful creation; route changes clean up recording/playback resources without completing the durable conversation.

The Sessions table and dashboard refinements remain independent of this restoration. Keep this composition intact in future styling changes unless the user explicitly requests a different layout.

### Settings

Route `/settings`, in the overview layout with Settings selected in the sidebar. Frontend only: there is no preferences API yet, so values are saved to this browser's localStorage through `features/settings/preferences.js`, which validates every stored value and falls back to defaults. Saved values don't change app behaviour yet.

Settings is deliberately minimal: one centered 640px column (16px inset, 12px on phones), like a system settings screen. No avatars, icons, sliders, section navigation or Save/Cancel buttons.

1. PageHeader “Settings” / “Changes are saved automatically.” Every change is written immediately; a failed write shows one error toast.
2. Three `SettingsGroup`s, 20px apart: a 12px secondary title above a zero-padding white Card whose rows are split by hairline Dividers. Each `SettingsRow` (12px/16px padding) has a 13px name and an optional 12px hint on the left and its control on the right; on phones the control drops below and fills the width.
   - Profile: Name Input (220px) with a separate same-height primary Save button 8px to its right (not joined, never a small button). Save is disabled until the name changes; Enter also saves. On phones the input fills the row beside Save.
   - Learning: Daily goal Select (120px, 10–60 min); Level Segmented (Beginner/Intermediate/Advanced, stacked on phones) whose hint is the selected level's description.
   - Tutor voice (`VoiceSettingsGroup`, see below).
   - Microphone and tutor speed are not here: they are changed in a session from the composer's plus menu.
3. Tutor voice follows `plans/voice-settings-plan.md` and is the one setting saved explicitly, on the backend rather than in the browser:
   - Voice Select (220px) grouped “American English” (`af_*`) then “British English” (`bf_*`), female English Kokoro voices only and never `v0` variants. Each option and the selected value show the readable name with the exact key as a caption (Heart · af_heart). The hint reads “Saved: Name · key”. Default `af_heart`.
   - Preview row (stacked): a full-width Input with a short default sentence (max 200 characters) joined to a Preview button (`Space.Compact`). Preview shows loading, then becomes Stop while playing; Enter also previews. Changing voice, saving or leaving the page stops it. Previews never change the saved voice.
   - Footer row: a status caption (“Name isn't saved yet.” or “Your tutor speaks every reply in this voice.”), Cancel while there is an unsaved choice, and primary Save (“Save tutor voice”) with loading; success shows a toast.
   - Errors are banner Alerts inside the card: a load failure is a warning with Retry that keeps the default voice; preview and save failures are closable errors. A 404 says the voice settings aren't available on the backend yet.
   - API (`features/settings/api.js`): `GET /api/settings`, `PATCH /api/settings` `{ voice }`, `GET /api/settings/voices` (falls back to the bundled `VOICE_CATALOG`), `POST /api/settings/voice-preview` `{ voice, text }` → audio. Voice replies stay always on; there is no mute or voice-replies toggle.

Not offered on purpose: account deletion (Danger Zone), account preferences (language, appearance, analytics), practice focus, reminders, notifications, subscription, live transcription (transcripts arrive only after the learner stops speaking), noise reduction (the microphone always requests the browser's noise suppression) and auto playback (voice replies are always on).

## 9. Data, state and accessibility

The dashboard shows only real data. `dashboardLoader` makes one `GET /api/dashboard` request with the browser's IANA time zone, so days, streaks, “today” and the month boundaries follow the learner's calendar; a failed load uses the route error page. Every number is counted on the backend from stored sessions (active time), lesson attempts and reviews, the study plan, completed weekly reports, vocabulary and settings. The client only formats and slices it (for example the 4 / 8 week toggle). Do not infer learning accuracy from session/message counts, and keep unmeasured skills (pronunciation, listening) off the dashboard.

- Use labels for every icon-only action and accessible names for search/filter/range controls.
- Retain semantic heading levels, keyboard activation, visible Ant Design focus states, modal escape/close actions, and chart labels.
- The sidebar New session button shows loading and prevents duplicate requests via useCreateSession. On success it navigates to the new session; on failure it stays on the current screen and shows an Ant message error toast.
- Disabled Lessons and Vocabulary navigation items say they are coming soon; they don't link anywhere.
- Validate no horizontal page overflow at 320px, 390px, tablet, and desktop widths, including long/wrapping text.

## 10. Extending the system

1. Build with Ant Design components under the existing provider.
2. Reuse semanticTone, chartPalette, MetricCard, PageHeader, PanelHeading and DistributionChart where appropriate.
3. Add shared visual decisions to designSystem.js; consume resolved theme tokens in components.
4. Add only geometry/scrolling/wrapping CSS and the documented micro-interactions to index.css, deriving shared spacing from the provider's variables. Any transition needs a prefers-reduced-motion override.
5. Keep route pages in pages, reusable overview components in components/overview, feature data/actions in features, and navigation shells in layouts.
6. Update this document whenever shared tokens, dimensions, component contracts, responsive rules or data semantics change.
7. Verify lint/build and relevant behavior tests; visually inspect desktop and phone layouts. Never trade away live chat functionality to match a static screenshot.
