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

export const chartDimensions = { plotHeight: 176, loadingHeight: 258 }
export const chatDimensions = { width: 920, height: 720 }

// The practice reference uses a different type scale from the compact overview.
// Keep its scoped overrides here so colors and future theme changes still have
// one source of truth, without changing dashboard/session-list typography.
export const lessonTheme = {
  token: { fontFamily: 'Arial, Helvetica, sans-serif' },
  components: {
    Card: { headerFontSize: 18, bodyPadding: 20 },
    Menu: { itemHeight: 48, itemMarginBlock: 12, collapsedWidth: 76, collapsedIconSize: 24 },
  },
}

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
    fontSize: 14,
    fontSizeHeading1: 28,
    fontSizeHeading2: 24,
    fontSizeHeading3: 20,
    fontSizeHeading4: 18,
    fontWeightStrong: 600,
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
    controlHeight: 36,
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
      itemHeight: 44, itemMarginBlock: 4, itemMarginInline: 8,
      itemBorderRadius: 10, itemColor: colors.secondary,
      iconSize: 20, collapsedIconSize: 22, collapsedWidth: shellDimensions.collapsedSidebar,
      activeBarBorderWidth: 0,
    },
    Card: { bodyPadding: 16, headerFontSize: 16, headerHeight: 48 },
    Statistic: { contentFontSize: 24, titleFontSize: 14 },
    Table: {
      headerBg: colors.canvas, headerColor: colors.secondary,
      rowHoverBg: colors.canvas, cellPaddingBlock: 12, cellPaddingInline: 16,
      borderColor: colors.border,
      headerSortActiveBg: colors.canvas, bodySortBg: colors.surface,
    },
    Button: { primaryShadow: 'none', fontWeight: 600 },
  },
}
