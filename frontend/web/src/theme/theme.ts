import { createTheme } from '@mui/material/styles';

/**
 * MUI theme mapped to the Learnदूत design-system tokens (src/design-system/tokens.json),
 * as its README prescribes: primary.main → action-fill, primary.contrastText → ink-on-bhagwa,
 * divider → border-subtle, outlined input border → border-strong.
 *
 * Bhagwa is a fill, never an ink: #ff6a00 with white text is 2.87:1, so the contrast text is
 * black (7.3:1) and orange text uses action-text (5.42:1).
 */
export const brand = {
  black: '#000000',
  bhagwa: '#ff6a00',
  white: '#ffffff',
} as const;

const tokens = {
  actionFill: brand.bhagwa,
  actionFillHover: 'rgb(178, 74, 0)',
  actionText: 'rgb(178, 74, 0)',
  inkOnBhagwa: brand.black,
  borderSubtle: 'rgba(0, 0, 0, 0.12)',
  borderStrong: '#757575',
  fontSans: 'Inter, system-ui, -apple-system, "Segoe UI", Roboto, "Noto Sans Devanagari", "Noto Sans", sans-serif',
} as const;

export const theme = createTheme({
  palette: {
    mode: 'light',
    primary: { main: tokens.actionFill, dark: tokens.actionFillHover, contrastText: tokens.inkOnBhagwa },
    secondary: { main: brand.black, contrastText: brand.white },
    background: { default: brand.white, paper: brand.white },
    text: { primary: brand.black },
    divider: tokens.borderSubtle,
    error: { main: '#d32f2f' },
    warning: { main: '#ed6c02' },
    info: { main: '#0288d1' },
    success: { main: '#2e7d32' },
  },
  typography: { fontFamily: tokens.fontSans },
  shape: { borderRadius: 8 },
  components: {
    MuiButton: { defaultProps: { disableElevation: true } },
    MuiAppBar: { defaultProps: { elevation: 0, color: 'inherit' } },
    MuiLink: { styleOverrides: { root: { color: tokens.actionText } } },
    MuiOutlinedInput: {
      styleOverrides: { notchedOutline: { borderColor: tokens.borderStrong } },
    },
  },
});
