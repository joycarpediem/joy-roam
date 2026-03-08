import { useCallback, useEffect, useRef, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { getDailyNotes, createDailyNote } from '../lib/api'
import type { DailyNoteResponse } from '../lib/api'

export function JournalFeed() {
  const [notes, setNotes] = useState<DailyNoteResponse[]>([])
  const [loading, setLoading] = useState(true)
  const [loadingMore, setLoadingMore] = useState(false)
  const [hasMore, setHasMore] = useState(true)
  const observerRef = useRef<HTMLDivElement>(null)
  const navigate = useNavigate()

  // Initial load
  useEffect(() => {
    setLoading(true)
    getDailyNotes(undefined, 10)
      .then((data) => {
        setNotes(data)
        setHasMore(data.length >= 10)
      })
      .catch(() => {})
      .finally(() => setLoading(false))
  }, [])

  // Load more on scroll
  const loadMore = useCallback(async () => {
    if (loadingMore || !hasMore || notes.length === 0) return
    setLoadingMore(true)
    const lastTitle = notes[notes.length - 1].page.title
    try {
      const more = await getDailyNotes(lastTitle, 10)
      if (more.length === 0) {
        setHasMore(false)
      } else {
        setNotes((prev) => [...prev, ...more])
        setHasMore(more.length >= 10)
      }
    } catch {
      // ignore
    }
    setLoadingMore(false)
  }, [notes, loadingMore, hasMore])

  // Intersection observer for infinite scroll
  useEffect(() => {
    const el = observerRef.current
    if (!el) return
    const observer = new IntersectionObserver(
      (entries) => {
        if (entries[0].isIntersecting) loadMore()
      },
      { threshold: 0.1 }
    )
    observer.observe(el)
    return () => observer.disconnect()
  }, [loadMore])

  async function handleNewNote() {
    try {
      const page = await createDailyNote()
      // If the note already exists, navigate to it; otherwise prepend
      const exists = notes.find((n) => n.page.id === page.id)
      if (!exists) {
        setNotes((prev) => [
          { page, is_today: true },
          ...prev.filter((n) => !n.is_today),
        ])
      }
    } catch {
      // ignore
    }
  }

  if (loading) {
    return <div className="feed-loading">Loading journal...</div>
  }

  return (
    <div className="journal-feed">
      <div className="feed-header">
        <h1 className="feed-title">Journal</h1>
        <button className="new-note-btn" onClick={handleNewNote}>
          + New daily note
        </button>
      </div>

      {notes.length === 0 && (
        <div className="feed-empty">
          No daily notes yet. Click "New daily note" to start.
        </div>
      )}

      {notes.map((note) => (
        <DailyNoteCard
          key={note.page.id}
          note={note}
          onTitleClick={() =>
            navigate(`/page/${encodeURIComponent(note.page.title)}`)
          }
        />
      ))}

      <div ref={observerRef} className="feed-sentinel" />
      {loadingMore && <div className="feed-loading-more">Loading more...</div>}
    </div>
  )
}

interface DailyNoteCardProps {
  note: DailyNoteResponse
  onTitleClick: () => void
}

/** Strip bullet markers and render [[links]] as clickable tags */
function renderContentPreview(content: string) {
  // Strip leading "- " from each line, collapse indent
  const lines = content
    .split('\n')
    .map((line) => line.replace(/^\s*-\s?/, '').trim())
    .filter((line) => line.length > 0)
    .slice(0, 8) // Show first 8 meaningful lines as preview

  return lines.map((line, i) => {
    // Split on [[...]] to render links as styled spans
    const parts = line.split(/(\[\[[^\]]+\]\])/)
    return (
      <div key={i} className="daily-note-line">
        {parts.map((part, j) => {
          const match = part.match(/^\[\[(.+)\]\]$/)
          if (match) {
            return (
              <Link
                key={j}
                to={`/page/${encodeURIComponent(match[1])}`}
                className="wiki-link"
              >
                [[{match[1]}]]
              </Link>
            )
          }
          return <span key={j}>{part}</span>
        })}
      </div>
    )
  })
}

function DailyNoteCard({ note, onTitleClick }: DailyNoteCardProps) {
  return (
    <div className="daily-note-card">
      <h2 className="daily-note-title" onClick={onTitleClick}>
        {note.page.title}
        {note.is_today && <span className="today-badge">Today</span>}
      </h2>
      <div className="daily-note-content">
        {note.page.content ? (
          <div className="daily-note-text">{renderContentPreview(note.page.content)}</div>
        ) : (
          <div className="daily-note-empty">Empty note - click title to edit</div>
        )}
      </div>

    </div>
  )
}
