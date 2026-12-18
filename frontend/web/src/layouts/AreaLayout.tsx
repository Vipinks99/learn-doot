import { AppBar, Box, Chip, Container, Toolbar } from '@mui/material';
import { Link as RouterLink, Outlet } from 'react-router-dom';
import type { Area } from '@/app/areas';
import { Wordmark } from '@/layouts/Wordmark';

export function AreaLayout({ area }: { area: Area }) {
  return (
    <Box sx={{ minHeight: '100vh', display: 'flex', flexDirection: 'column' }}>
      <AppBar position="static" sx={{ borderBottom: 1, borderColor: 'divider' }}>
        <Toolbar sx={{ gap: 2 }}>
          <Box component={RouterLink} to="/" sx={{ textDecoration: 'none' }}>
            <Wordmark />
          </Box>
          <Chip label={area.label} color="primary" size="small" />
        </Toolbar>
      </AppBar>
      <Container component="main" sx={{ py: 4, flexGrow: 1 }}>
        <Outlet />
      </Container>
    </Box>
  );
}
