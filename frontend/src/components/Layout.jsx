import { useCallback, useEffect, useMemo, useState } from 'react';
import { Link, NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom';
import {
  BarChart3,
  Bell,
  CalendarDays,
  ChevronDown,
  DoorOpen,
  LayoutDashboard,
  LogOut,
  Menu,
  UsersRound,
  X,
} from 'lucide-react';
import { api } from '../api';
import { useAuth } from '../auth';
import { formatMonthDay, formatTime, roleLabel } from '../utils';
import BrandMark from './BrandMark';
import { useToast } from './Toast';
import { Avatar } from './ui';

const NAV_SECTIONS = [
  {
    label: '日常',
    items: [
      { to: '/', label: '工作台', icon: LayoutDashboard, end: true },
      { to: '/meetings', label: '会议管理', icon: CalendarDays },
      { to: '/rooms', label: '会议室', icon: DoorOpen },
      { to: '/notifications', label: '消息中心', icon: Bell, badge: true },
    ],
  },
  {
    label: '管理',
    items: [
      { to: '/statistics', label: '统计分析', icon: BarChart3, adminOnly: true },
      { to: '/organization', label: '组织与员工', icon: UsersRound, adminOnly: true },
    ],
  },
];

function pageTitle(pathname) {
  if (pathname === '/') return '工作台';
  if (pathname === '/meetings/new') return '发起会议';
  if (/^\/meetings\/\d+\/edit$/.test(pathname)) return '编辑会议';
  if (/^\/meetings\/\d+$/.test(pathname)) return '会议详情';
  if (pathname.startsWith('/meetings')) return '会议管理';
  if (pathname.startsWith('/rooms')) return '会议室';
  if (pathname.startsWith('/notifications')) return '消息中心';
  if (pathname.startsWith('/statistics')) return '统计分析';
  if (pathname.startsWith('/organization')) return '组织与员工';
  if (pathname.startsWith('/profile')) return '个人中心';
  return '会序';
}

export default function Layout() {
  const { user, logout } = useAuth();
  const { toast } = useToast();
  const location = useLocation();
  const navigate = useNavigate();
  const [mobileOpen, setMobileOpen] = useState(false);
  const [managementOpen, setManagementOpen] = useState(false);
  const [unread, setUnread] = useState(0);
  const [now, setNow] = useState(() => new Date());
  const isAdmin = user?.role === 'admin';
  const title = useMemo(() => pageTitle(location.pathname), [location.pathname]);
  const flatNav = useMemo(
    () => NAV_SECTIONS.flatMap((section) => section.items).filter((item) => !item.adminOnly || isAdmin),
    [isAdmin],
  );

  const refreshUnread = useCallback(async () => {
    try {
      const data = await api('/notifications?unread_only=true');
      setUnread(data.unread_count || 0);
    } catch {
      // 全局 401 已由 api 客户端处理；这里静默忽略网络抖动
    }
  }, []);

  useEffect(() => {
    refreshUnread();
    const handler = () => refreshUnread();
    window.addEventListener('notifications:refresh', handler);
    const timer = window.setInterval(refreshUnread, 30000);
    return () => {
      window.removeEventListener('notifications:refresh', handler);
      window.clearInterval(timer);
    };
  }, [refreshUnread, location.pathname]);

  useEffect(() => {
    const timer = window.setInterval(() => setNow(new Date()), 30000);
    return () => window.clearInterval(timer);
  }, []);

  useEffect(() => {
    setMobileOpen(false);
    setManagementOpen(false);
    document.title = `${title} · 会序`;
  }, [location.pathname, title]);

  useEffect(() => {
    if (!mobileOpen) return undefined;
    const onKey = (event) => {
      if (event.key === 'Escape') setMobileOpen(false);
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [mobileOpen]);

  useEffect(() => {
    if (!managementOpen) return undefined;
    const onPointerDown = (event) => {
      if (!event.target.closest('.management-menu')) setManagementOpen(false);
    };
    const onKeyDown = (event) => {
      if (event.key === 'Escape') setManagementOpen(false);
    };
    document.addEventListener('pointerdown', onPointerDown);
    window.addEventListener('keydown', onKeyDown);
    return () => {
      document.removeEventListener('pointerdown', onPointerDown);
      window.removeEventListener('keydown', onKeyDown);
    };
  }, [managementOpen]);

  async function handleLogout() {
    await logout();
    toast('已安全退出登录', 'info');
    navigate('/login', { replace: true });
  }

  return (
    <div className="app-shell">
      <header className="topbar">
        <div className="topbar-inner">
          <Link to="/" className="brand" aria-label="会序首页">
            <BrandMark size={34} />
            <span className="brand-copy">
              <strong>会序</strong>
              <small>企业会议管理</small>
            </span>
          </Link>

          <nav className="topnav" aria-label="主导航">
            {flatNav.filter((item) => !item.adminOnly).map((item) => {
              const Icon = item.icon;
              return (
                <NavLink
                  key={item.to}
                  to={item.to}
                  end={item.end}
                  className={({ isActive }) => `nav-link ${isActive ? 'nav-link-active' : ''}`}
                >
                  <Icon size={16} strokeWidth={1.8} />
                  <span>{item.label}</span>
                  {item.badge && unread > 0 && (
                    <span className="nav-badge">{unread > 99 ? '99+' : unread}</span>
                  )}
                </NavLink>
              );
            })}
            {isAdmin && (
              <div className="management-menu">
                <button
                  type="button"
                  className={`nav-link management-trigger ${location.pathname.startsWith('/statistics') || location.pathname.startsWith('/organization') ? 'nav-link-active' : ''}`}
                  aria-expanded={managementOpen}
                  aria-haspopup="menu"
                  onClick={() => setManagementOpen((value) => !value)}
                >
                  <UsersRound size={16} strokeWidth={1.8} />
                  <span>管理</span>
                  <ChevronDown size={14} className="management-chevron" />
                </button>
                {managementOpen && (
                  <div className="management-popover" role="menu">
                    <NavLink to="/statistics" role="menuitem" className="management-item" onClick={() => setManagementOpen(false)}>
                      <BarChart3 size={16} /> <span>统计分析</span>
                    </NavLink>
                    <NavLink to="/organization" role="menuitem" className="management-item" onClick={() => setManagementOpen(false)}>
                      <UsersRound size={16} /> <span>组织与员工</span>
                    </NavLink>
                  </div>
                )}
              </div>
            )}
          </nav>

          <div className="topbar-right">
            <div className="topbar-today" aria-hidden="true">
              <span className="topbar-date">{formatMonthDay(now, { weekday: true })}</span>
              <strong className="topbar-clock">{formatTime(now)}</strong>
            </div>
            <Link
              to="/notifications"
              className="icon-button topbar-bell"
              aria-label={`消息中心，${unread} 条未读`}
            >
              <Bell size={19} />
              {unread > 0 && <span className="notification-count">{unread > 99 ? '99+' : unread}</span>}
            </Link>
            <Link to="/profile" className="topbar-user" aria-label="个人中心">
              <Avatar name={user?.name} size="sm" />
              <span className="topbar-user-copy">
                <strong>{user?.name}</strong>
                <small>{user?.department_name || roleLabel(user?.role)}</small>
              </span>
            </Link>
            <button
              type="button"
              className="icon-button topbar-logout"
              onClick={handleLogout}
              title="退出登录"
              aria-label="退出登录"
            >
              <LogOut size={18} />
            </button>
            <button
              type="button"
              className="icon-button mobile-menu-btn"
              onClick={() => setMobileOpen(true)}
              aria-label="打开导航"
            >
              <Menu size={21} />
            </button>
          </div>
        </div>
      </header>

      {mobileOpen && <div className="sidebar-overlay" onClick={() => setMobileOpen(false)} />}

      <aside className={`sidebar mobile-drawer ${mobileOpen ? 'sidebar-open' : ''}`} aria-label="移动端导航">
        <div className="mobile-drawer-head">
          <Link to="/" className="brand" aria-label="会序首页">
            <BrandMark size={32} />
            <span className="brand-copy">
              <strong>会序</strong>
              <small>企业会议管理</small>
            </span>
          </Link>
          <button
            type="button"
            className="icon-button"
            onClick={() => setMobileOpen(false)}
            aria-label="关闭导航"
          >
            <X size={20} />
          </button>
        </div>

        <nav className="mobile-nav" aria-label="移动端主导航">
          {NAV_SECTIONS.map((section) => {
            const items = section.items.filter((item) => !item.adminOnly || isAdmin);
            if (!items.length) return null;
            return (
              <div className="nav-section" key={section.label}>
                <div className="nav-section-label">{section.label}</div>
                {items.map((item) => {
                  const Icon = item.icon;
                  return (
                    <NavLink
                      key={item.to}
                      to={item.to}
                      end={item.end}
                      className={({ isActive }) => `nav-link ${isActive ? 'nav-link-active' : ''}`}
                    >
                      <Icon size={18} strokeWidth={1.9} />
                      <span>{item.label}</span>
                      {item.badge && unread > 0 && (
                        <span className="nav-badge">{unread > 99 ? '99+' : unread}</span>
                      )}
                    </NavLink>
                  );
                })}
              </div>
            );
          })}
        </nav>

        <div className="sidebar-tip">
          <span className="sidebar-tip-label">签到规则</span>
          <p>签到通道在会议开始前 30 分钟开放，会议结束时自动关闭。</p>
        </div>

        <div className="sidebar-user">
          <Link to="/profile" className="sidebar-user-info">
            <Avatar name={user?.name} size="md" />
            <span className="sidebar-user-copy">
              <strong>{user?.name}</strong>
              <small>{user?.department_name || roleLabel(user?.role)}</small>
            </span>
          </Link>
          <button type="button" className="icon-button" onClick={handleLogout} aria-label="退出登录">
            <LogOut size={18} />
          </button>
        </div>
      </aside>

      <main className="page-container">
        <Outlet />
      </main>
    </div>
  );
}
