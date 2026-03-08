import { useState, useRef, useEffect } from 'react'
import { useNavigate } from 'react-router-dom'
import { searchPages } from '../lib/api'
import type { SearchResult } from '../lib/api'
import { useDebounce } from '../hooks/useDebounce'

interface TopBarProps {
  sidebarOpen: boolean
  onToggleSidebar: () => void
}

export function TopBar({ sidebarOpen, onToggleSidebar }: TopBarProps) {
  const [query, setQuery] = useState('')
  const [results, setResults] = useState<SearchResult[]>([])
  const [showResults, setShowResults] = useState(false)
  const [selectedIndex, setSelectedIndex] = useState(-1)
  const debouncedQuery = useDebounce(query, 200)
  const navigate = useNavigate()
  const inputRef = useRef<HTMLInputElement>(null)
  const containerRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    if (!debouncedQuery.trim()) {
      setResults([])
      return
    }
    searchPages(debouncedQuery).then(setResults).catch(() => setResults([]))
  }, [debouncedQuery])

  useEffect(() => {
    setSelectedIndex(-1)
  }, [results])

  function handleKeyDown(e: React.KeyboardEvent) {
    if (e.key === 'ArrowDown') {
      e.preventDefault()
      setSelectedIndex((i) => Math.min(i + 1, results.length - 1))
    } else if (e.key === 'ArrowUp') {
      e.preventDefault()
      setSelectedIndex((i) => Math.max(i - 1, 0))
    } else if (e.key === 'Enter' && selectedIndex >= 0) {
      e.preventDefault()
      navigateToResult(results[selectedIndex])
    } else if (e.key === 'Escape') {
      setShowResults(false)
      inputRef.current?.blur()
    }
  }

  function navigateToResult(result: SearchResult) {
    navigate(`/page/${encodeURIComponent(result.title)}`)
    setQuery('')
    setShowResults(false)
  }

  useEffect(() => {
    function handleClick(e: MouseEvent) {
      if (containerRef.current && !containerRef.current.contains(e.target as Node)) {
        setShowResults(false)
      }
    }
    document.addEventListener('mousedown', handleClick)
    return () => document.removeEventListener('mousedown', handleClick)
  }, [])

  return (
    <header className="topbar">
      <button className="topbar-toggle" onClick={onToggleSidebar} title="Toggle sidebar">
        {sidebarOpen ? '\u2630' : '\u2630'}
      </button>
      <div className="topbar-brand" onClick={() => navigate('/')} style={{ cursor: 'pointer' }}>
        Joy-Roam
      </div>
      <div className="search-container" ref={containerRef}>
        <input
          ref={inputRef}
          className="search-input"
          type="text"
          placeholder="Search pages..."
          value={query}
          onChange={(e) => {
            setQuery(e.target.value)
            setShowResults(true)
          }}
          onFocus={() => setShowResults(true)}
          onKeyDown={handleKeyDown}
        />
        {showResults && results.length > 0 && (
          <div className="search-dropdown">
            {results.map((r, i) => (
              <div
                key={r.id}
                className={`search-result ${i === selectedIndex ? 'selected' : ''}`}
                onClick={() => navigateToResult(r)}
                onMouseEnter={() => setSelectedIndex(i)}
              >
                <div className="search-result-title">{r.title}</div>
                <div
                  className="search-result-snippet"
                  dangerouslySetInnerHTML={{ __html: r.snippet }}
                />
              </div>
            ))}
          </div>
        )}
      </div>

    </header>
  )
}
