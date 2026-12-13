import { useEffect, useState } from 'react';
import {
  Activity,
  AlertOctagon,
  Bot,
  Database,
  FileSpreadsheet,
  FileText,
  FlaskConical,
  Gauge,
  GitCompare,
  LayoutDashboard,
  LogOut,
  Menu,
  MessageSquareCode,
  Moon,
  Plug,
  Settings,
  Sun,
  X,
} from 'lucide-react';
import { NavLink, Outlet, useLocation } from 'react-router-dom';
import { getHealth } from '../services/api';
import { useTheme } from '../context/themeState';

const navGroups = [
  {
    label: 'OVERVIEW',
    items: [
      { label: 'Dashboard', path: '/', icon: LayoutDashboard },
      { label: 'RAG Systems', path: '/integrations', icon: Plug },
      { label: 'RAG Playground', path: '/playground', icon: MessageSquareCode },
    ],
  },
  {
    label: 'BENCHMARKING',
    items: [
      { label: 'Datasets', path: '/datasets', icon: Database },
      { label: 'Benchmark Runs', path: '/benchmarks', icon: FlaskConical },
      { label: 'Evaluation Results', path: '/results', icon: Gauge },
      { label: 'System Comparison', path: '/comparison', icon: GitCompare },
      { label: 'Failure Analysis', path: '/failures', icon: AlertOctagon },
    ],
  },
  {
    label: 'ASSETS & SYSTEM',
    items: [
      { label: 'Documents', path: '/documents', icon: FileText },
      { label: 'Reports', path: '/reports', icon: FileSpreadsheet },
      { label: 'Settings', path: '/settings', icon: Settings },
    ],
  },
];

const routeTitles = Object.fromEntries(
  navGroups.flatMap((g) => g.items.map((item) => [item.path, item.label]))
);

export function AppShell({ user, onLogout }) {
  const location = useLocation();
  const { theme, toggleTheme } = useTheme();
  const [mobileOpen, setMobileOpen] = useState(false);
  const [apiStatus, setApiStatus] = useState('checking');

  const basePath = '/' + (location.pathname.split('/')[1] || '');
  const pageTitle = routeTitles[basePath] || 'Evaluation Results';

  useEffect(() => {
    let active = true;
    getHealth()
      .then(() => active && setApiStatus('online'))
      .catch(() => active && setApiStatus('offline'));
    return () => {
      active = false;
    };
  }, []);

  return (
    <div className="app-shell">
      <aside className={`sidebar ${mobileOpen ? 'sidebar-open' : ''}`}>
        <div className="brand-row">
          <div className="brand-logo">
            <Activity size={18} strokeWidth={2.3} />
          </div>
          <div className="brand-text">
            <strong>
              RAG<span>LAB</span>
            </strong>
            <small>Evaluation Platform</small>
          </div>
          <button
            className="icon-button mobile-only"
            onClick={() => setMobileOpen(false)}
            aria-label="Close navigation"
          >
            <X size={18} />
          </button>
        </div>

        <nav className="side-nav" aria-label="Primary navigation">
          {navGroups.map((group) => (
            <div key={group.label} className="nav-section">
              <div className="nav-section-label">{group.label}</div>
              {group.items.map((item) => {
                const Icon = item.icon;
                return (
                  <NavLink
                    key={item.path}
                    to={item.path}
                    end={item.path === '/'}
                    onClick={() => setMobileOpen(false)}
                    className={({ isActive }) => `nav-item ${isActive ? 'active' : ''}`}
                  >
                    <Icon size={16} />
                    <span>{item.label}</span>
                  </NavLink>
                );
              })}
            </div>
          ))}
        </nav>

        <div className="sidebar-footer">
          <div className="sidebar-user-card">
            <div className="avatar-badge">{(user?.username || user?.full_name || user?.email || 'U')[0].toUpperCase()}</div>
            <div className="user-info">
              <strong>{user?.username ? `@${user.username}` : (user?.full_name || user?.email)}</strong>
              <span>{user?.email}</span>
            </div>
          </div>
        </div>
      </aside>

      {mobileOpen && (
        <button className="nav-backdrop" aria-label="Close menu" onClick={() => setMobileOpen(false)} />
      )}

      <div className="main-area">
        <header className="topbar">
          <div className="topbar-left">
            <button
              className="icon-button mobile-only"
              onClick={() => setMobileOpen(true)}
              aria-label="Open navigation"
            >
              <Menu size={19} />
            </button>
            <div className="breadcrumb">
              <Bot size={15} className="muted-icon" />
              <span>RAGLAB</span>
              <span className="sep">/</span>
              <strong>{pageTitle}</strong>
            </div>
          </div>

          <div className="topbar-right">
            <div className={`api-pill ${apiStatus}`}>
              <span className="dot" />
              {apiStatus === 'checking' ? 'Checking API' : apiStatus === 'online' ? 'Backend Online' : 'Backend Offline'}
            </div>
            <button
              type="button"
              className="icon-button"
              onClick={toggleTheme}
              title={`Switch to ${theme === 'light' ? 'dark' : 'light'} theme`}
              aria-label="Toggle theme"
            >
              {theme === 'light' ? <Moon size={16} /> : <Sun size={16} />}
            </button>
            <button
              type="button"
              className="btn btn-ghost btn-sm"
              onClick={onLogout}
              title="Sign out"
            >
              <LogOut size={15} />
              <span className="hide-sm">Sign out</span>
            </button>
          </div>
        </header>

        <main className="page-container">
          <Outlet context={{ apiStatus }} />
        </main>
      </div>
    </div>
  );
}
