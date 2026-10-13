# English Learning design system

This is the implementation contract for the frontend. The dashboard follows the supplied Lingua reference: a pale canvas, white rounded cards, blue accents, quiet dividers, semantic icon circles, four learning metrics, a speaking chart, a practice donut, and compact lesson/session/vocabulary panels. The product uses the neutral “English Learning” name and a small outlined book icon; it has no marketing tagline in the shell. The dashboard fills the available main area, with a small outer inset and breathing room between cards. Typography and actions stay compact and light.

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
| Dashboard example content | `src/features/sessions/dashboardPreview.js` | Presentation-only fixtures; never persist or send to the tutor |

All UI uses Ant Design: Layout, Flex, Row/Col, Typography, Card, Statistic, Avatar, Badge, Tag, Button, Input, Select, Drawer, Menu, Modal, Alert, Skeleton and Spin. Icons come from `@ant-design/icons`. Recharts owns chart rendering. Do not recreate controls or icons with CSS or custom SVG.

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
| Buttons, including New session and View all | Button.fontWeight + fontSize/fontSizeSM | 13px default / 12px small, weight 400 |
| Session chat | Root fontFamily / appTheme | Poppins, same 13px body and 12px metadata as dashboard |

The shared strong weight is 500, so hierarchy comes from size, alignment and color rather than heavy bold text. Buttons use normal weight 400. Explicit fontSizeSM 12px preserves legible metadata even though the base font is 13px.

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
- Surfaces: white cards on the pale canvas, a quiet 1px outline, no decorative gradients or animations. The speaking area uses a flat primary fill at 12% opacity.
- Shadows: root boxShadow is `0 4px 20px rgba(30, 65, 110, 0.04)`; boxShadowSecondary is `0 2px 12px rgba(30, 65, 110, 0.03)`. Do not add individual page shadows.
- Avatars: metrics use 32px circles with 16px icons; dashboard list rows use 36px avatars. Lesson avatars are square; session avatars are circular.
- Controls: small/default/large heights are 28/32/44px. Use large inputs for primary mobile text entry. Ant Design owns disabled, focus, hover, loading and error presentation.

## 5. Root component theme

| Component | Shared settings |
| --- | --- |
| Layout | Pale body and white sidebar; no global top header on overview or session chat |
| Menu | 40px items, 4px vertical/4px horizontal item margins, 10px inline padding, 13px text, 8px item radius, 16px outlined icons, 18px collapsed icons, 8px icon-to-label gap, no active border bar |
| Card | 16px body padding, 44px default header, 14px default header font |
| Statistic | 24px content, 13px title; weight 500 from the shared strong token |
| Table | Sessions uses small size: 8px block / 16px inline cell padding; pale header, subtle hover, shared border color. Default size remains 12px block / 16px inline |
| Button | 400 weight, 13px default text, 32px default height, no primary shadow; Ant Design shapes and interaction states |

Dashboard cards use `PanelHeading` inside their bodies instead of Card's divided title bar. This matches the reference's uninterrupted card surface. Do not use CSS overrides to redraw Ant Design controls.

## 6. Dashboard composition

The page uses Flex for its vertical stack and Ant Design Row/Col for grids.

1. Page heading: Dashboard, Welcome back, Zain, Preview data tag, current local date, and the live New session action. The tag tooltip explains that learning metrics and lists are samples.
2. Four MetricCards: Total Sessions 28; Speaking Score 78 / 100; Grammar Accuracy 86%; Vocabulary Learned 342. Each has a semantic avatar, value and month-over-month sample change. The upper row pairs a muted label with a small icon on the right. The lower row aligns the value on the left and a compact change/caption stack on the right. Values share a consistent baseline; suffixes remain smaller and lighter. Rows wrap safely at narrow widths.
3. Chart row: Speaking Progress spans 14/24 columns and Practice by Category 10/24 at xl and above. Below xl they stack.
4. Lower row: Upcoming Lessons, Recent Sessions and Vocabulary Progress each span 8/24 columns at xl. At md, lessons and sessions share a row and vocabulary spans the full width. On phones all three stack.
5. Small sample-data caption, with saved conversations available through Sessions.

The screenshot's sidebar promotion and full-width promotional footer are absent. Keep the dashboard focused on its reference panels.

### Chart specifications

- Speaking progress: 180px plot, linear line, 2px primary stroke, 3.5px dots with a white 1.5px outline, 0–100 Y domain and ticks at 0/25/50/75/100. The date axis hides overlapping ticks automatically. The selector changes between the last eight and four sample weeks; it is an actual control.
- Practice donut: 180px square on desktop, 138px on phones. Vocabulary donut: 138px. Both use 69% inner and 96% outer radii, clockwise sectors starting at the top, and 2px container-colored separators.
- Donut centers display 12.5h / Total practice and 342 / words learned. The donut wrapper explicitly owns position: relative and fixed square geometry; its Ant Flex label overlay explicitly uses position: absolute and inset: 0. This anchors the label to the donut instead of the card or legend even during responsive rendering. Labels ignore pointer events. Legends show matching color, name and percentage.
- ResponsiveContainer measures width; parents provide definite height. Disable chart animation so screenshots, keyboard inspection and layout remain stable.
- Tooltip content uses Ant Card and Typography. Recharts accessibilityLayer is enabled; charts have descriptive aria-labels including sample status. Legends retain the numerical distribution outside the graphic.
- Keep charts and dependent panels lazy-loaded on the dashboard route. Sessions and practice do not download the chart module.

### Lists and interactions

Dashboard list rows have a 62px minimum height, 8px vertical padding, compact avatars, wrapping text, and an accessible arrow button. Rows grow if content wraps. Separators use the shared border token; the final row has none.

- Upcoming lessons: three illustrative lesson rows. The arrow opens a sample detail modal; Start a new conversation uses the existing live creation flow. The preview lesson is not installed as tutor context or a scheduled appointment.
- Recent sessions: four illustrative rows with date, duration and score. Sample scores at or above 80 use a success Tag; others use processing. Row arrows open sample details; View all goes to real saved Sessions. Never manufacture durable session IDs.
- Vocabulary: four word-type categories and a 7 day sample streak. View all opens sample vocabulary details. The streak is visible presentation data, not an activity counter.
- Details use Ant Modal with a title, explicit sample-content notice, keyboard/escape handling and a close action. Creation errors remain visible in the page Alert.

## 7. Navigation and responsiveness

Use Ant Design's breakpoints: xs under 576px, sm 576px, md 768px, lg 992px, xl 1200px. Layout CSS has additional narrow-phone adjustments where needed.

| Element | Wide screen | Tablet / phone |
| --- | --- | --- |
| Overview sidebar | 216px on dashboard | 64px rail below lg; absent below sm |
| Sessions sidebar | 64px rail | Absent below sm |
| Navigation | Dashboard and Sessions routes; Lessons/Vocabulary link to dashboard panels; Settings visibly disabled | Dashboard/Sessions menu below content, so navigation remains available without a top header |
| Dashboard content | Full main-column width, no maximum width, 16px inset on all sides, 16px card/section gaps | 12px inset at 640px and below; gaps remain 16px |
| Sessions content | Full main-column width, no maximum-width cap, 16px inset; table fills its card without side padding | 12px inset at 640px and below; table scrolls internally with Resume fixed on the right |
| Session chat | Preserve the lesson workspace: compact icon rail, lesson header, chat/voice composer, and four learning panels; 2:1 columns, 16px outer inset/gap | Below 992px stack conversation and learning panels; 12px inset/gap on phones, with 44px composer controls |
| Metrics | Four at xl | Two at sm; one per row on phones, preserving readable labels and suffixes |
| Charts | 14:10 at xl | Stacked below xl; donut reduced on phones; at under 375px the donut and legend stack |
| Lower panels | Three at xl | Two plus full-width vocabulary at md; stacked below md |
| Page actions | Beside the heading | Wrap below the heading |

CSS must keep min-width: 0 on flexible text/chart columns and overflow-wrap: anywhere on titles. Keep horizontal overflow inside the Sessions table, never on the page. Do not set fixed card heights that clip wrapped content.

## 8. Other screens

### Sessions list

Sessions follows the dashboard's full-width layout, 16px section/card gaps, 13px Poppins body, 12px metadata, 500 strong text and 400 button weight. The page title and default-size New session action stay compact. SessionMetrics uses the same MetricCard component and 16px gutters.

The table card has zero body padding. There is no centered maximum-width wrapper or additional side gutter around the table. Preserve normal cell padding for readable column alignment. Only the compact filter toolbar above it has a 16px inset.

The toolbar includes Saved conversations, a visible filtered-result count, title/ID search, status and date filters, and Clear filters when needed. Desktop controls use the 32px default height. Phone controls use 44px large size, wrap and fill the available width.

The table uses small Ant Design size, quiet separators and the shared pale header. Conversation cells contain a 32px semantic avatar and a wrapping title without repeating generic subtitles. Date/time uses a compact two-line stack; message counts are centered; duration remains unknown when not recorded. Status Tags combine icons with explicit In progress or Completed text. Active rows have a visible Resume link button; its right-hand column remains fixed during horizontal scrolling. Completed rows show an unavailable-transcript indicator, not a fake action.

Sorting, filters and pagination operate on the latest 50 real backend records. Pagination stays inside the card, with aligned 16px horizontal inset. Empty states use Ant Empty; errors remain visible. Keep horizontal scrolling inside the table instead of widening the page. The footer states the returned-data window and completed-transcript limitation.

### Session chat

Preserve the established lesson-and-chat composition when refining this page. A request to make it compact means smaller typography, controls, gaps and insets within this layout; it does not authorize replacing it with a plain centered chat card or removing the lesson panels.

PracticeLayout uses the same root appTheme as the dashboard: Poppins, 13px body, 12px supporting text, 500 strong weight and 400 button weight. Desktop navigation uses the existing compact 64px icon rail with Sessions selected. The global top header, search box and profile bar remain omitted.

- Workspace: desktop 2:1 grid with 16px outer spacing and gutters. The left column has a compact lesson header and a conversation card; the right has Lesson Progress, Target Phrases, Key Vocabulary and Performance This Session. Below 1200px use 1.65:1 columns and suppress optional phrase examples/word types; below 992px stack the columns. Phones use 12px insets/gaps. Never clip essential controls or remove the panels just to fit a narrow viewport.
- Lesson header: preserve the reference lesson illustration, title, description, target-phrase chips, Preview/Practice notice and existing lesson-navigation affordance. Use 48px illustration, 18px heading, 12px description, 16px Card body padding and token-based chip insets. Back to sessions and New conversation remain accessible as compact icon actions beside the lesson title, outside the composer. Lesson navigation still explains that the library is not connected.
- Conversation: history scrolls independently inside the left card; composer remains visible. Preserve alternating tutor/learner alignment, highlighted target phrases and rounded bubbles. Both tutor and learner messages show only bubbles, with no participant labels or empty label rows. Tutor replies align left and learner messages align right. Do not show participant avatars, timestamps or voice-message badges in preview or live messages; the typing indicator has no avatar either. Bubbles can use the full available width up to 640px, without an avatar gutter. Use 13px text, 8px block / 12px inline bubble padding and 8px radius. Learner bubbles use colorPrimaryBg and tutor bubbles colorFillAlter. Text wraps and preserves line breaks. Audio replay controls remain available below audio-bearing replies.
- Composer: preserve the pill-shaped voice composer, centered microphone and crisp vector waveform bars. Send belongs inside the text-entry box, not in the voice row. The left plus button directly reveals a compact Ant Card containing a borderless TextArea and a circular primary Send button at the right; it does not open a menu. When expanded, the icon changes to Close and hides the field without clearing its draft. The field receives focus at the end of the draft; the toggle exposes aria-expanded and aria-controls. Back and New conversation belong in the lesson header, outside this composer. Composer buttons use Ant Design circle shape with matching width and height: 32×32px plus/send controls and a 40×40px microphone on desktop; all three are 44×44px on phones. Use middle size for desktop secondary buttons and large for phones: do not combine a large button’s 44px minimum width with an explicit 32px height. Disable flex shrinking. Microphone dimensions come from chatDimensions.microphone and have a matching minimum width. Plus/send glyphs use 16px sizing; the microphone glyph uses fontSizeHeading3 (18px), making the outlined icon smaller and lighter with more space inside its circle. VoiceWaveform renders native SVG lines in matching 160×32px areas; never crop the waveform from a screenshot or use a raster image. SVG strokes use colorPrimary and round line caps. The waveforms use a 4px gap to the microphone and fill their viewports without aspect-ratio letterboxing, keeping the visible bars close to the button. A three-column layout reserves equal edge space so the microphone remains centered after removing Send from the voice row. Hide waveforms on phones. The requested waveform is an explicit exception to the general prohibition on custom SVG artwork. The text-entry Card uses colorFillAlter, 8px body padding, a token-colored focus-within outline, 13px text, and a one-to-four-line TextArea. Send sits inside the same surface at the lower right, retains a circular shape, and is disabled for blank drafts or unavailable states. The text field flexes without overlapping Send, including on phones. Enter sends, Shift+Enter inserts a newline, composition input is preserved and the limit remains 2000 characters.
- Learning panels: keep all four panels and their reference content. Use the root 14px Card titles, 12px supporting text, 12px panel spacing, compact Progress, 16px phrase-state icons and 18px performance values. Vocabulary and phrase rows wrap without hiding essential terms.
- Preview: before starting, the supplied lesson transcript, progress and scores are explicitly labeled reference content. Starting voice or sending text replaces the sample transcript, clears sample scores, and counts target phrases only from actual learner messages. Sample data never enters the tutor context or persisted session history.
- Micro-interaction: the microphone gently scales to 92% while pressed and gains a token-colored ring while active. Vector bars animate with a subtle stagger while the microphone starts or listens, and stay still when muted, stopped, processing or playing a reply. This indicates voice state, not measured sound amplitude. Honor prefers-reduced-motion by disabling the press scaling and bar animation. The requested microphone feedback is an explicit exception to the general prohibition on decorative animation.
- State: preserve visible Alert errors, Spin during connection/startup/reply and the cancellable silence countdown with Progress. During recording the microphone mute/unmute control remains available and affects input only.
- Voice: automatic reply playback and per-message Play reply/Stop audio remain enabled, including the manual browser-autoplay fallback. Do not add a voice-replies toggle. New conversation resets the old connection only after successful creation; route changes clean up recording/playback resources without completing the durable conversation.

The Sessions table and dashboard refinements remain independent of this restoration. Keep this composition intact in future styling changes unless the user explicitly requests a different layout.

## 9. Data, state and accessibility

The dashboard currently prioritizes visual review and intentionally uses fixtures even when saved sessions exist. Its lightweight dashboardLoader supplies the date without requesting the backend. The Preview data tag and caption disclose the sample mode. Real data remains on the Sessions route. Dates derive from the user's browser locale/timezone; the preview graph/session dates are relative to the dashboard date.

Before replacing fixtures with live learning data, add an adapter for measured scores, categories, vocabulary and streaks. Do not infer learning accuracy from session/message counts. Keep unknown metrics unknown, preserve loading/error/empty states, and remove Preview data only when every visible metric has a real source or is individually marked as a sample.

- Use labels for every icon-only action and accessible names for search/filter/range controls.
- Retain semantic heading levels, keyboard activation, visible Ant Design focus states, modal escape/close actions, and chart labels.
- Disabled Settings navigation states that it is coming soon; it does not route to a missing page.
- New session shows loading and prevents duplicate requests using useCreateSession. Failed creation preserves the current screen and presents a visible error.
- Validate no horizontal page overflow at 320px, 390px, tablet, and desktop widths, including long/wrapping text.

## 10. Extending the system

1. Build with Ant Design components under the existing provider.
2. Reuse semanticTone, chartPalette, MetricCard, PageHeader, PanelHeading and DistributionChart where appropriate.
3. Add shared visual decisions to designSystem.js; consume resolved theme tokens in components.
4. Add only geometry/scrolling/wrapping CSS to index.css, deriving shared spacing from the provider's variables.
5. Keep route pages in pages, reusable overview components in components/overview, feature data/actions in features, and navigation shells in layouts.
6. Update this document whenever shared tokens, dimensions, component contracts, responsive rules or data semantics change.
7. Verify lint/build and relevant behavior tests; visually inspect desktop and phone layouts. Never trade away live chat functionality to match a static screenshot.
