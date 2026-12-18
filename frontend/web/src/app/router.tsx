import { createBrowserRouter } from 'react-router-dom';
import { AreaLayout } from '@/layouts/AreaLayout';
import { PublicLayout } from '@/layouts/PublicLayout';
import { AreaHome } from '@/pages/AreaHome';
import { HomePage } from '@/pages/HomePage';
import { LoginPage } from '@/pages/LoginPage';
import { NotFoundPage } from '@/pages/NotFoundPage';
import { AREAS } from '@/app/areas';

// Areas are UI groupings only. Authorization is enforced by the owning backend service.
export const router = createBrowserRouter([
  {
    element: <PublicLayout />,
    children: [
      { path: '/', element: <HomePage /> },
      { path: '/login', element: <LoginPage /> },
    ],
  },
  ...AREAS.map((area) => ({
    path: area.basePath,
    element: <AreaLayout area={area} />,
    children: [{ index: true, element: <AreaHome area={area} /> }],
  })),
  { path: '*', element: <NotFoundPage /> },
]);
