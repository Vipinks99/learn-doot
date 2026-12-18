import { Typography } from '@mui/material';
import type { Area } from '@/app/areas';

export function AreaHome({ area }: { area: Area }) {
  return (
    <>
      <Typography variant="h5" component="h1" fontWeight={700} gutterBottom>
        {area.label}
      </Typography>
      <Typography color="text.secondary">{area.description}</Typography>
    </>
  );
}
