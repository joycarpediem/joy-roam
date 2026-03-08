import { useEffect, useState } from 'react'
import { useNavigate, useLocation } from 'react-router-dom'
import { getBookmarks, getRecentPages } from '../lib/api'
import type { PageResponse } from '../lib/api'

interface SidebarProps {
  open: boolean
}

export function Sidebar({ open }: SidebarProps) {
  const [bookmarks, setBookmarks] = useState<PageResponse[]>([])
  const [recent, setRecent] = useState<PageResponse[]>([])
  const navigate = useNavigate()
  const location = useLocation()

  useEffect(() => {
    getBookmarks().then(setBookmarks).catch(() => {})
    getRecentPages().then(setRecent).catch(() => {})
  }, [location.pathname])

  return (
    <aside className={`sidebar ${open ? '' : 'closed'}`}>
      <nav className="sidebar-nav">
        <div
          className={`sidebar-nav-item ${location.pathname === '/' ? 'active' : ''}`}
          onClick={() => navigate('/')}
        >
          Journal
        </div>
        <div
          className={`sidebar-nav-item ${location.pathname === '/browse' ? 'active' : ''}`}
          onClick={() => navigate('/browse')}
        >
          Browse
        </div>
      </nav>

      {bookmarks.length > 0 && (
        <div className="sidebar-section">
          <div className="sidebar-section-title">Favourites</div>
          {bookmarks.map((p) => (
            <div
              key={p.id}
              className="sidebar-item"
              onClick={() => navigate(`/page/${encodeURIComponent(p.title)}`)}
            >
              {p.title}
            </div>
          ))}
        </div>
      )}

      <div className="sidebar-section">
        <div className="sidebar-section-title">Recent</div>
        {recent.length === 0 && (
          <div className="sidebar-empty">No recent pages</div>
        )}
        {recent.slice(0, 10).map((p) => (
          <div
            key={p.id}
            className="sidebar-item"
            onClick={() => navigate(`/page/${encodeURIComponent(p.title)}`)}
          >
            {p.title}
          </div>
        ))}
      </div>
    </aside>
  )
}
