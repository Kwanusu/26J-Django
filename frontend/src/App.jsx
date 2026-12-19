import { Route, Routes } from 'react-router-dom'
import Layout from './components/Layout'
import RequireAuth from './components/RequireAuth'
import Home from './pages/Home'
import Stories from './pages/Stories'
import Article from './pages/Article'
import Writers from './pages/Writers'
import Login from './pages/Login'
import Register from './pages/Register'
import Write from './pages/Write'
import Support from './pages/Support'
import Visit from './pages/Visit'
import Profile from './pages/Profile'
import NotFound from './pages/NotFound'
import AdminLayout from './admin/AdminLayout'
import Overview from './admin/Overview'
import { ActivityPage, ArticlesPage, CommentsPage, PaymentsPage, SubscribersPage, UsersPage } from './admin/pages'

export default function App() {
  return (
    <Routes>
      {/* Sign in and sign up are full-screen pages without the masthead */}
      <Route path="login" element={<Login />} />
      <Route path="register" element={<Register />} />
      <Route element={<Layout />}>
        <Route index element={<Home />} />
        <Route path="stories" element={<Stories />} />
        <Route path="articles/:id" element={<Article />} />
        <Route path="writers" element={<Writers />} />
        <Route path="visit" element={<Visit />} />
        <Route path="profile" element={<RequireAuth><Profile /></RequireAuth>} />
        <Route path="write" element={<RequireAuth><Write /></RequireAuth>} />
        <Route path="write/:id" element={<RequireAuth><Write /></RequireAuth>} />
        <Route path="support" element={<RequireAuth><Support /></RequireAuth>} />
        <Route path="admin" element={<AdminLayout />}>
          <Route index element={<Overview />} />
          <Route path="users" element={<UsersPage />} />
          <Route path="articles" element={<ArticlesPage />} />
          <Route path="comments" element={<CommentsPage />} />
          <Route path="subscribers" element={<SubscribersPage />} />
          <Route path="payments" element={<PaymentsPage />} />
          <Route path="activity" element={<ActivityPage />} />
        </Route>
        <Route path="*" element={<NotFound />} />
      </Route>
    </Routes>
  )
}
