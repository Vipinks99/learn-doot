import { Paper, Typography } from '@mui/material';

// Auth flow is pending the Auth Service LLD (token/cookie strategy is an open decision).
export function LoginPage() {
  return (
    <Paper variant="outlined" sx={{ p: 4, maxWidth: 420, mx: 'auto' }}>
      <Typography variant="h5" component="h1" fontWeight={700} gutterBottom>
        Sign in
      </Typography>
      <Typography color="text.secondary">Sign-in will be available once Auth Service is implemented.</Typography>
    </Paper>
  );
}
