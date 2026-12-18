import { Button, Card, CardActions, CardContent, Grid2 as Grid, Stack, Typography } from '@mui/material';
import { Link as RouterLink } from 'react-router-dom';
import { AREAS } from '@/app/areas';

export function HomePage() {
  return (
    <Stack spacing={4}>
      <Typography variant="h4" component="h1" fontWeight={700}>
        Discover coaching institutes and educators
      </Typography>
      <Grid container spacing={2}>
        {AREAS.map((area) => (
          <Grid key={area.key} size={{ xs: 12, sm: 6, md: 3 }}>
            <Card variant="outlined" sx={{ height: '100%' }}>
              <CardContent>
                <Typography variant="h6">{area.label}</Typography>
                <Typography variant="body2" color="text.secondary">
                  {area.description}
                </Typography>
              </CardContent>
              <CardActions>
                <Button component={RouterLink} to={area.basePath} size="small">
                  Open
                </Button>
              </CardActions>
            </Card>
          </Grid>
        ))}
      </Grid>
    </Stack>
  );
}
