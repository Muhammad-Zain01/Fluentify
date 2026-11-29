// The only source of brand styling. Ant Design derives hover/active palettes
// from these seeds; pages consume useToken(), not their own color constants.
const colors = {
  primary: '#0066ff',
  success: '#05a86b',
  error: '#ef476f',
  warning: '#f59a18',
  purple: '#7c2bff',
  text: '#10132d',
  secondary: '#52648b',
  muted: '#7182a6',
  border: '#e7edf6',
  canvas: '#f5f9fd',
  surface: '#ffffff',
  subtle: '#f0f5fa',
  primarySubtle: '#e8f2ff',
}

export const shellDimensions = {
  sidebar: 216,
  collapsedSidebar: 64,
  header: 64,
  content: 1280,
}

// Pressable controls stand on a solid bottom edge and sink into it when pressed.
// Only things that can be clicked get the full depth, so the edge itself means "click me".
export const pressable = { depth: 3, depthSmall: 2, neutralEdge: '#d3deed' }

// Conversation text reads larger than UI text: messages are the content of a session.
export const chatText = { fontSize: 15, lineHeight: 1.6 }

export const chartDimensions = { plotHeight: 180, loadingHeight: 250, categoryDonut: 180, vocabularyDonut: 138 }

// Geometry and semantic styles shared by dashboard cards and preview details.
export const dashboardDimensions = { listAvatar: 36, listRow: 62 }

// Segmented controls placed straight on the page canvas, where the default
// subtle track would blend in: a white track and a tinted selected item.
export const canvasSegmentedTheme = {
  components: {
    Segmented: { trackBg: colors.surface, itemHoverBg: colors.subtle, itemSelectedBg: colors.primarySubtle, itemSelectedColor: colors.primary },
  },
}

export function semanticTone(token, tone = 'primary') {
  const tones = {
    primary: [token.colorPrimary, token.colorPrimaryBg],
    success: [token.colorSuccess, token.colorSuccessBg],
    error: [token.colorError, token.colorErrorBg],
    warning: [token.colorWarning, token.colorWarningBg],
    purple: [token.purple, token.purple1],
    neutral: [token.colorTextSecondary, token.colorFillAlter],
  }
  const [color, background] = tones[tone] || tones.primary
  return { color, background }
}

export function chartPalette(token) {
  return [token.colorPrimary, token.blue5, token.blue4, token.blue3, token.blue2]
}
export const chatDimensions = { width: 920, height: 720, microphone: 40, waveformWidth: 160, waveformHeight: 32, emptyIcon: 64 }

// Elevation, tinted with the text color so shadows read as depth rather than grey haze.
// Ant Design reads boxShadowSecondary for every popup (Select, Dropdown, DatePicker,
// Popover, Popconfirm, Tooltip), boxShadow for Modal/Drawer/Message, and
// boxShadowTertiary for subtle surfaces.
const shadowColor = '16, 19, 45'
const elevation = {
  overlay: `0 12px 32px rgba(${shadowColor}, 0.12), 0 2px 6px rgba(${shadowColor}, 0.06)`,
  popup: `0 8px 24px rgba(${shadowColor}, 0.10), 0 2px 6px rgba(${shadowColor}, 0.05)`,
  surface: `0 1px 2px rgba(${shadowColor}, 0.04)`,
}

// Keyboard/focus ring shared by every input-like control.
const focusRing = 'rgba(0, 102, 255, 0.12)'
const focusShadow = `0 0 0 3px ${focusRing}`

export const appTheme = {
  token: {
    // Brand and semantic colors
    colorPrimary: colors.primary,
    colorPrimaryBg: colors.primarySubtle,
    colorPrimaryBgHover: '#deebff',
    colorInfo: colors.primary,
    colorSuccess: colors.success,
    colorSuccessBg: '#e8faf2',
    colorWarning: colors.warning,
    colorError: colors.error,
    purple: colors.purple,
    // Text, surfaces and lines
    colorText: colors.text,
    colorTextSecondary: colors.secondary,
    colorTextTertiary: colors.muted,
    colorBgLayout: colors.canvas,
    colorBgContainer: colors.surface,
    colorBgElevated: colors.surface,
    colorFillAlter: colors.subtle,
    colorBorder: colors.border,
    colorBorderSecondary: colors.border,
    colorSplit: colors.border,
    // Hover/selected rows in menus, selects, tables and pickers
    controlItemBgHover: colors.subtle,
    controlItemBgActive: '#e8f2ff',
    controlItemBgActiveHover: '#deebff',
    controlOutline: focusRing,
    controlOutlineWidth: 3,
    // Typography
    fontFamily: 'Poppins, "Helvetica Neue", Arial, sans-serif',
    fontSize: 13,
    fontSizeSM: 12,
    fontSizeLG: 14,
    fontSizeHeading1: 24,
    fontSizeHeading2: 22,
    fontSizeHeading3: 18,
    fontSizeHeading4: 16,
    fontWeightStrong: 500,
    // Shape, spacing and sizing
    borderRadius: 8,
    borderRadiusLG: 12,
    borderRadiusSM: 6,
    borderRadiusXS: 4,
    sizeUnit: 4,
    sizeStep: 4,
    padding: 16,
    paddingSM: 12,
    paddingLG: 20,
    paddingXL: 24,
    margin: 16,
    marginLG: 20,
    marginXL: 24,
    controlHeight: 32,
    controlHeightLG: 44,
    controlHeightSM: 28,
    // Elevation
    boxShadow: elevation.overlay,
    boxShadowSecondary: elevation.popup,
    boxShadowTertiary: elevation.surface,
  },
  components: {
    Layout: {
      bodyBg: colors.canvas, siderBg: colors.surface, lightSiderBg: colors.surface,
      headerBg: colors.surface, headerHeight: shellDimensions.header, headerPadding: '0 24px',
    },
    Menu: {
      itemHeight: 40, itemMarginBlock: 4, itemMarginInline: 4, itemPaddingInline: 10,
      itemFontSize: 13, itemBorderRadius: 8, itemColor: colors.secondary,
      iconSize: 16, collapsedIconSize: 16, collapsedWidth: shellDimensions.collapsedSidebar,
      iconMarginInlineEnd: 8,
      activeBarBorderWidth: 0,
    },
    Card: { bodyPadding: 16, headerFontSize: 14, headerHeight: 44 },
    Statistic: { contentFontSize: 24, titleFontSize: 13 },
    // White header with muted labels and no column dividers; selected rows use the primary tint.
    Table: {
      headerBg: colors.surface, headerColor: colors.secondary, headerSplitColor: 'transparent',
      headerSortActiveBg: colors.surface, headerSortHoverBg: colors.subtle, bodySortBg: 'transparent',
      rowHoverBg: colors.canvas, rowSelectedBg: '#f3f8ff', rowSelectedHoverBg: '#e8f2ff',
      cellPaddingBlock: 12, cellPaddingInline: 16, cellPaddingBlockSM: 8, cellPaddingInlineSM: 16,
      borderColor: colors.border,
    },
    // The pressable edge is drawn in index.css, so Ant Design's own button shadows stay off.
    Button: {
      primaryShadow: 'none', defaultShadow: 'none', dangerShadow: 'none', fontWeight: 500,
      borderRadius: 10, borderRadiusLG: 12, borderRadiusSM: 8, defaultBorderColor: pressable.neutralEdge,
    },
    // Inputs share one focus ring and a primary hover border.
    Input: { activeShadow: focusShadow, hoverBorderColor: colors.primary },
    InputNumber: { activeShadow: focusShadow, hoverBorderColor: colors.primary },
    DatePicker: { activeShadow: focusShadow, hoverBorderColor: colors.primary, cellActiveWithRangeBg: '#e8f2ff' },
    Select: {
      hoverBorderColor: colors.primary, activeOutlineColor: focusRing,
      optionHeight: 32, optionPadding: '6px 10px', optionActiveBg: colors.subtle,
      optionSelectedBg: '#e8f2ff', optionSelectedColor: colors.primary, optionSelectedFontWeight: 500,
    },
    Segmented: {
      trackBg: colors.subtle, trackPadding: 2, itemColor: colors.secondary, itemHoverColor: colors.text,
      itemHoverBg: 'rgba(16, 19, 45, 0.04)', itemSelectedBg: colors.surface, itemSelectedColor: colors.text,
    },
    Tag: { defaultBg: colors.subtle, defaultColor: colors.secondary },
    Switch: { handleShadow: `0 1px 2px rgba(${shadowColor}, 0.2)` },
    Modal: { titleFontSize: 16, contentBg: colors.surface, headerBg: colors.surface },
    Popover: { titleMinWidth: 160 },
    Dropdown: { paddingBlock: 6 },
    Tooltip: { maxWidth: 280 },
    Pagination: { itemActiveBg: '#e8f2ff' },
  },
}

// Component props applied app-wide by the root ConfigProvider, so pages don't repeat them.
export const componentDefaults = {
  // Filled tags with no trailing gap; pass variant="outlined" for an outlined tag.
  tag: { variant: 'filled', style: { marginInlineEnd: 0 } },
}
