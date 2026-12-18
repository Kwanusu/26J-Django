import { Navigate, useLocation } from 'react-router-dom'
import { useAuth } from '../lib/auth'

/** Wrap a page that needs a signed-in user; sends visitors to /login and back again afterwards. */
export default function RequireAuth({ children }) {
  const { isAuthenticated } = useAuth()
  const location = useLocation()
  if (!isAuthenticated) return <Navigate to="/login" replace state={{ from: location.pathname }} />
  return children
}
