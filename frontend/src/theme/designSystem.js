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
}

export const shellDimensions = {
  sidebar: 216,
  collapsedSidebar: 64,
  header: 64,
  content: 1280,
}

export const chartDimensions = { plotHeight: 180, loadingHeight: 250, categoryDonut: 180, vocabularyDonut: 138, sparklineWidth: 96, sparklineHeight: 40 }

// Geometry and semantic styles shared by dashboard cards and preview details.
export const dashboardDimensions = { listAvatar: 36, listRow: 62 }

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

export const appTheme = {
  token: {
    colorPrimary: colors.primary,
    colorPrimaryBg: '#e8f2ff',
    colorPrimaryBgHover: '#deebff',
    colorInfo: colors.primary,
    colorSuccess: colors.success,
    colorSuccessBg: '#e8faf2',
    colorWarning: colors.warning,
    colorError: colors.error,
    purple: colors.purple,
    colorText: colors.text,
    colorTextSecondary: colors.secondary,
    colorTextTertiary: colors.muted,
    colorBgLayout: colors.canvas,
    colorBgContainer: colors.surface,
    colorFillAlter: colors.subtle,
    colorBorder: colors.border,
    colorBorderSecondary: colors.border,
    fontFamily: 'Poppins, "Helvetica Neue", Arial, sans-serif',
    fontSize: 13,
    fontSizeSM: 12,
    fontSizeLG: 14,
    fontSizeHeading1: 24,
    fontSizeHeading2: 22,
    fontSizeHeading3: 18,
    fontSizeHeading4: 16,
    fontWeightStrong: 500,
    borderRadius: 8,
    borderRadiusLG: 12,
    borderRadiusSM: 6,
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
    boxShadow: '0 4px 20px rgba(30, 65, 110, 0.04)',
    boxShadowSecondary: '0 2px 12px rgba(30, 65, 110, 0.03)',
  },
  components: {
    Layout: {
      bodyBg: colors.canvas, siderBg: colors.surface, lightSiderBg: colors.surface,
      headerBg: colors.surface, headerHeight: shellDimensions.header, headerPadding: '0 24px',
    },
    Menu: {
      itemHeight: 40, itemMarginBlock: 4, itemMarginInline: 4, itemPaddingInline: 10,
      itemFontSize: 13, itemBorderRadius: 8, itemColor: colors.secondary,
      iconSize: 16, collapsedIconSize: 18, collapsedWidth: shellDimensions.collapsedSidebar,
      iconMarginInlineEnd: 8,
      activeBarBorderWidth: 0,
    },
    Card: { bodyPadding: 16, headerFontSize: 14, headerHeight: 44 },
    Statistic: { contentFontSize: 24, titleFontSize: 13 },
    Table: {
      headerBg: colors.canvas, headerColor: colors.secondary,
      rowHoverBg: colors.canvas, cellPaddingBlock: 12, cellPaddingInline: 16,
      cellPaddingBlockSM: 8, cellPaddingInlineSM: 16,
      borderColor: colors.border,
      headerSortActiveBg: colors.canvas, bodySortBg: colors.surface,
    },
    Button: { primaryShadow: 'none', fontWeight: 400 },
  },
}
