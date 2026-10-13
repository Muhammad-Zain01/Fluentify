# Frontend UI rules

- Use Ant Design (`antd`) components for all frontend UI: layout, typography, inputs, buttons, switches, message containers, loading indicators, and alerts.
- Keep the interface focused on a single chat: conversation history and a compact composer. Do not add sidebars, page headers, dashboards, decorative panels, or promotional sections unless explicitly requested.
- Do not add a top header, global header conversation search box, or “Local practice” header tag; these are intentionally omitted from the current interface.
- Keep sidebar navigation minimal: use small, thin outlined icons, compact text, left alignment, and a small icon-to-label gap.
- Use Ant Design defaults and theme tokens for a consistent appearance. Put shared theme changes in the root `ConfigProvider`. Use token-based component styles only where needed, such as distinguishing user and tutor messages; avoid hardcoded colors and one-off control redesigns.
- Keep custom CSS limited to chat layout, responsive sizing, scrolling, and text wrapping. Do not recreate Ant Design controls or add custom SVG icons and decorative animations.
- Voice replies are always enabled; do not add a mute or voice-replies toggle. Preserve automatic playback and replay, including the manual playback fallback when browser autoplay is blocked.
- Preserve text entry, microphone recording, new conversations, accessible labels, and visible loading and error states when simplifying the UI.
