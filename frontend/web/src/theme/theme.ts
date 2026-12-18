import { createTheme } from '@mui/material/styles';

// Brand palette (HLD §19.1): black, bhagwa orange, white.
export const brand = {
  black: '#000000',
  bhagwa: '#FF6A00',
  white: '#FFFFFF',
} as const;

export const theme = createTheme({
  palette: {
    primary: { main: brand.bhagwa, contrastText: brand.white },
    secondary: { main: brand.black, contrastText: brand.white },
    background: { default: brand.white, paper: brand.white },
    text: { primary: brand.black },
  },
  typography: {
    fontFamily: [
      'Inter',
      'system-ui',
      '-apple-system',
      '"Segoe UI"',
      'Roboto',
      '"Noto Sans Devanagari"',
      '"Noto Sans"',
      'sans-serif',
    ].join(','),
  },
  shape: { borderRadius: 8 },
  components: {
    MuiButton: { defaultProps: { disableElevation: true } },
    MuiAppBar: { defaultProps: { elevation: 0, color: 'inherit' } },
  },
});
