import { createBrowserRouter } from 'react-router-dom';
import { AREAS } from '@/app/areas';
import { RequireAuth } from '@/auth/RequireAuth';
import { PublicLayout } from '@/layouts/PublicLayout';
import { SignedInLayout } from '@/layouts/SignedInLayout';
import { AreaHome } from '@/pages/AreaHome';
import { HomePage } from '@/pages/HomePage';
import { LoginPage } from '@/pages/LoginPage';
import { NotFoundPage } from '@/pages/NotFoundPage';
import { RegisterPage } from '@/pages/RegisterPage';
import { SessionsPage } from '@/pages/SessionsPage';
import { VerifyEmailPage } from '@/pages/VerifyEmailPage';

// Areas are UI groupings only. Authorization is enforced by the owning backend service.
export const router = createBrowserRouter([
  {
    element: <PublicLayout />,
    children: [
      { path: '/', element: <HomePage /> },
      { path: '/login', element: <LoginPage /> },
      { path: '/register', element: <RegisterPage /> },
      { path: '/verify-email', element: <VerifyEmailPage /> },
    ],
  },
  {
    element: (
      <RequireAuth>
        <SignedInLayout />
      </RequireAuth>
    ),
    children: [
      ...AREAS.map((area) => ({ path: area.basePath, element: <AreaHome area={area} /> })),
      { path: '/account/sessions', element: <SessionsPage /> },
    ],
  },
  { path: '*', element: <NotFoundPage /> },
]);
