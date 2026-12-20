import { useEffect } from 'react';
import { Link, Navigate, Outlet, Route, Routes, useLocation } from 'react-router-dom';
import { ArrowLeft } from 'lucide-react';
import { useAuth } from './auth';
import Layout from './components/Layout';
import BrandMark from './components/BrandMark';
import { Spinner } from './components/ui';
import DashboardPage from './pages/DashboardPage';
import LoginPage from './pages/LoginPage';
import MeetingDetailPage from './pages/MeetingDetailPage';
import MeetingFormPage from './pages/MeetingFormPage';
import MeetingsPage from './pages/MeetingsPage';
import NotificationsPage from './pages/NotificationsPage';
import OrganizationPage from './pages/OrganizationPage';
import ProfilePage from './pages/ProfilePage';
import RoomsPage from './pages/RoomsPage';
import StatisticsPage from './pages/StatisticsPage';

function BootScreen() {
  return (
    <div className="boot-screen">
      <div className="boot-brand">
        <BrandMark size={32} />
        <strong>会序</strong>
      </div>
      <Spinner size={22} />
      <span>正在进入会议工作台…</span>
    </div>
  );
}

function ProtectedRoute() {
  const { user, booting } = useAuth();
  const location = useLocation();
  if (booting) return <BootScreen />;
  if (!user) {
    return <Navigate to="/login" replace state={{ from: `${location.pathname}${location.search}` }} />;
  }
  return <Outlet />;
}

function AdminOnly() {
  const { user } = useAuth();
  if (user?.role !== 'admin') return <Navigate to="/" replace />;
  return <Outlet />;
}

function ScrollToTop() {
  const { pathname } = useLocation();
  useEffect(() => {
    window.scrollTo({ top: 0, left: 0, behavior: 'auto' });
  }, [pathname]);
  return null;
}

function NotFoundPage() {
  return (
    <div className="not-found-page">
      <div className="not-found-card">
        <div className="not-found-code">404</div>
        <h1>没有找到这个页面</h1>
        <p>地址可能已经变更，或者你打开的链接不完整。</p>
        <Link to="/" className="btn btn-primary">
          <ArrowLeft size={16} /> 返回工作台
        </Link>
      </div>
    </div>
  );
}

export default function App() {
  return (
    <>
      <ScrollToTop />
      <Routes>
        <Route path="/login" element={<LoginPage />} />
        <Route element={<ProtectedRoute />}>
          <Route element={<Layout />}>
            <Route index element={<DashboardPage />} />
            <Route path="meetings" element={<MeetingsPage />} />
            <Route path="meetings/new" element={<MeetingFormPage />} />
            <Route path="meetings/:id" element={<MeetingDetailPage />} />
            <Route path="meetings/:id/edit" element={<MeetingFormPage />} />
            <Route path="rooms" element={<RoomsPage />} />
            <Route path="notifications" element={<NotificationsPage />} />
            <Route path="profile" element={<ProfilePage />} />
            <Route element={<AdminOnly />}>
              <Route path="organization" element={<OrganizationPage />} />
              <Route path="statistics" element={<StatisticsPage />} />
            </Route>
          </Route>
        </Route>
        <Route path="*" element={<NotFoundPage />} />
      </Routes>
    </>
  );
}
