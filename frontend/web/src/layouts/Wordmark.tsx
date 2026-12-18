import { Box, Typography } from '@mui/material';
import { brand } from '@/theme/theme';

/** Text wordmark placeholder until the approved SVG logo master exists (HLD §19.6). */
export function Wordmark() {
  return (
    <Typography component="span" variant="h6" sx={{ fontWeight: 800, lineHeight: 1 }}>
      <Box component="span" sx={{ color: brand.black }}>
        Learn
      </Box>
      <Box component="span" sx={{ color: brand.bhagwa }} lang="hi">
        दूत
      </Box>
    </Typography>
  );
}
