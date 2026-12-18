import { AppBar, Box, Button, Container, Toolbar } from '@mui/material';
import { Link as RouterLink, Outlet } from 'react-router-dom';
import { Wordmark } from '@/layouts/Wordmark';

export function PublicLayout() {
  return (
    <Box sx={{ minHeight: '100vh', display: 'flex', flexDirection: 'column' }}>
      <AppBar position="static" sx={{ borderBottom: 1, borderColor: 'divider' }}>
        <Toolbar>
          <Box component={RouterLink} to="/" sx={{ textDecoration: 'none', flexGrow: 1 }}>
            <Wordmark />
          </Box>
          <Button component={RouterLink} to="/login" variant="contained">
            Sign in
          </Button>
        </Toolbar>
      </AppBar>
      <Container component="main" sx={{ py: 4, flexGrow: 1 }}>
        <Outlet />
      </Container>
    </Box>
  );
}
