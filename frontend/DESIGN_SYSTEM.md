# Mira English design system

## Source of truth

`src/theme/designSystem.js` exports the root Ant Design theme and shared shell dimensions. `App.jsx` applies it once through ConfigProvider. Presentational components use `theme.useToken()` for colors, fonts, borders, and spacing. Layout CSS receives spacing variables derived from those tokens; do not add page-specific brand colors or recreate controls in CSS.

## Reference interpretation

All six supplied screenshots use the same light, blue-accented system. Sessions uses the compact icon sidebar from `sessions-overview.png`; dashboard uses the expanded sidebar from the library/settings references. Branding remains Mira English. Only implemented routes appear in navigation.

The images do not include a dashboard-specific reference, editable design tokens, font files, or a font name. The dashboard adapts their visual language. Following the compactness review, typography uses the user-requested Poppins rather than attempting to identify the screenshot font. Fontsource bundles Latin weights 400/500/600 locally through Vite; the browser makes no Google Fonts/CDN request. `fontFamily` remains centralized in the theme. The supplied copyright/license notice is preserved in `public/fonts/poppins-LICENSE.txt` and included in builds.

## Foundations

| Role | Token / value |
| --- | --- |
| Brand/actions/selected navigation | `colorPrimary`: `#0066ff` |
| Soft blue surface | `colorPrimaryBg`: `#e8f2ff` |
| Success/completed | `colorSuccess`: `#05a86b` |
| Pink metric/error | `colorError`: `#ef476f` |
| Warning | `colorWarning`: `#f59a18` |
| Purple metric | `purple`: `#7c2bff` (Ant Design derives its palette) |
| Heading/body | `colorText`: `#10132d` |
| Supporting text | `colorTextSecondary`: `#52648b` |
| Canvas | `colorBgLayout`: `#f5f9fd` |
| Card/sidebar/header | `colorBgContainer`: `#ffffff` |
| Subtle fill | `colorFillAlter`: `#f0f5fa` |
| Borders/dividers | `colorBorder` / `colorBorderSecondary`: `#e7edf6` |

- Typography: Poppins, 14px body; headings 28/24/20/18px; 24px metric values; 12px auxiliary captions/chart ticks; 600 strong weight. Do not scale the page using transforms/zoom or shrink body text to make content fit.
- Spacing: 4px base unit; standard layout rhythm 8/12/16/24/32px. Use Ant Flex gap, Row gutters, and padding/margin tokens.
- Radii: 6px small, 8px controls, 12px cards; avatar circles and status chips use Ant Design conventions.
- Controls: 28/36/44px small/default/large. Mobile input and main action controls retain the large size for readable text and touch targets. Ant Design derives primary hover, active, disabled, focus, and validation states.
- Surfaces: restrained borders, low-contrast shadows, no custom gradients or decorative animation. Tables use pale headers, white rows, and subtle hover states.

## Components and layouts

- `OverviewLayout`: 216px expanded sidebar / 64px icon rail; 64px header. Dashboard collapses below Ant Design's large breakpoint. Sessions keeps the icon rail for table space. Below the small breakpoint, an Ant Design Drawer replaces the rail so phones retain their full content width; navigation remains keyboard accessible.
- `PageHeader`: title, description, and optional action; wraps on small screens.
- `MetricCard` / `SessionMetrics`: shared four-card grid, small semantic icon circles, real counts, short explanatory captions; four columns on large screens and two on phones/tablets.
- `PracticeCharts`: dashboard-only, lazy-loaded Recharts module with a count-based bar chart and an active/completed donut. Parent width is measured by ResponsiveContainer; plot height is bounded at 176px. Colors/fonts come from Ant tokens, axes use integer counts, labels adapt to narrow widths, and tooltips support keyboard/screen-reader interaction. Animations are disabled. Zero-data states never fabricate sectors/counts.
- `SessionsTable`: conversation, date, messages, recorded duration, status, and resume action; compact mode for the dashboard. Horizontal scrolling stays inside the table on phones.
- Practice: follows `lesson-phrase-practice.png`, with a 76px rail, 74px top bar, 2:1 conversation/panel grid, lesson header/chips, alternating 48px avatars, and the pill-shaped keyboard/microphone/send composer. The right column contains Lesson Progress, Target Phrases, Key Vocabulary, and Performance This Session. Below the large breakpoint the columns stack; phones use drawer navigation. Text input, new conversation and Back are accessible through the keyboard/chat-actions menu. History scrolls independently.
- `lessonTheme` centrally scopes the reference's Arial/Helvetica typography and card/menu sizes to practice only; overview pages keep Poppins. The supplied unmodified screenshot is reused as static image-sprite artwork for the reference portraits, lesson icon and waveform, never as a full-page UI substitute.
- Content: maximum 1280px with 24px padding, reduced to token-based 16px on phones. Forms wrap; inputs retain labels and visible states. Card titles wrap rather than truncating on narrow phones.

## Honest data and scope

The API returns the latest 50 sessions. Summary cards explicitly reflect that window. Filters and pagination operate within it. Practice initially displays a labelled reference preview: sample transcript, timestamps, profile and scores reproduce the supplied image, but are never persisted or sent as tutor context. Starting/sending live practice replaces sample messages, removes sample scores, and counts only literal target phrases in current learner messages. This is not a measured assessment. Lesson-library search/navigation, vocabulary audio, notifications and authenticated profile are not connected; controls explain or indicate their unavailable state. No timer behavior or new backend schema is added. Existing voice and persistence behavior remain intact.

## Adding future UI

Use Ant Design components inside the root provider. Consume theme tokens for custom presentation; extend this theme when a new shared semantic value is needed. Keep feature data/actions in `features/`, route screens in `pages/`, reusable overview presentation in `components/overview/`, and layout-only CSS in `index.css`. Avoid separate color palettes for individual pages.
