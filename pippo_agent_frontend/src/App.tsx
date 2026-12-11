import { BrowserRouter, NavLink, Route, Routes } from 'react-router-dom'
import { LayoutDashboard, MessageSquareText, ListChecks, PlugZap, Settings as SettingsIcon, Sparkles } from 'lucide-react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import './App.css'
import { ChatPage } from './pages/Chat'
import { DashboardPage } from './pages/Dashboard'
import { TaskHistoryPage } from './pages/TaskHistory'
import { IntegrationsPage } from './pages/Integrations'
import { SettingsPage } from './pages/Settings'

const queryClient = new QueryClient()

const navigation = [
  { to: '/', label: 'Dashboard', icon: LayoutDashboard },
  { to: '/chat', label: 'Chat', icon: MessageSquareText },
  { to: '/tasks', label: 'Task history', icon: ListChecks },
  { to: '/integrations', label: 'Integrations', icon: PlugZap },
  { to: '/settings', label: 'Settings', icon: SettingsIcon },
]

function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <div className="app-shell">
          <aside className="sidebar">
            <NavLink to="/" className="brand" aria-label="Pippo dashboard">
              <span className="brand-mark"><Sparkles size={20} /></span>
              <span>Pippo</span>
            </NavLink>
            <nav>
              {navigation.map(({ to, label, icon: Icon }) => (
                <NavLink key={to} to={to} end={to === '/'} className={({ isActive }) => `nav-item ${isActive ? 'active' : ''}`}>
                  <Icon size={18} /><span>{label}</span>
                </NavLink>
              ))}
            </nav>
            <div className="profile"><span className="profile-avatar">PU</span><div><strong>Pippo User</strong><small>Personal workspace</small></div></div>
          </aside>
          <Routes>
            <Route path="/" element={<DashboardPage />} />
            <Route path="/chat" element={<ChatPage />} />
            <Route path="/tasks" element={<TaskHistoryPage />} />
            <Route path="/integrations" element={<IntegrationsPage />} />
            <Route path="/settings" element={<SettingsPage />} />
          </Routes>
        </div>
      </BrowserRouter>
    </QueryClientProvider>
  )
}

export default App
