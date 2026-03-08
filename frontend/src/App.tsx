import { useState } from 'react'
import { Routes, Route } from 'react-router-dom'
import { LinkAutocomplete } from './components/LinkAutocomplete'
import { Sidebar } from './components/Sidebar'
import { TopBar } from './components/TopBar'
import { JournalFeed } from './pages/JournalFeed'
import { PageView } from './pages/PageView'
import { BrowsePage } from './pages/BrowsePage'

export default function App() {
  const [sidebarOpen, setSidebarOpen] = useState(true)

  return (
    <div className="app-layout">
      <TopBar
        sidebarOpen={sidebarOpen}
        onToggleSidebar={() => setSidebarOpen(!sidebarOpen)}
      />
      <div className="app-body">
        <Sidebar open={sidebarOpen} />
        <main className={`app-main ${sidebarOpen ? '' : 'sidebar-closed'}`}>
          <Routes>
            <Route path="/" element={<JournalFeed />} />
            <Route path="/page/:title" element={<PageView />} />
            <Route path="/browse" element={<BrowsePage />} />
          </Routes>
        </main>
      </div>

      <LinkAutocomplete />
    </div>
  )
}
