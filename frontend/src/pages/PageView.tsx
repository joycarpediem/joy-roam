import { useEffect, useState } from 'react'
import { useParams, useNavigate } from 'react-router-dom'
import { getPage, toggleBookmark, deletePage } from '../lib/api'
import type { PageWithBacklinks } from '../lib/api'
import { BlockEditor } from '../components/BlockEditor'
import { ReadView } from '../components/ReadView'
import { Backlinks } from '../components/Backlinks'

export function PageView() {
  const { title } = useParams<{ title: string }>()
  const decodedTitle = title ? decodeURIComponent(title) : ''
  const [data, setData] = useState<PageWithBacklinks | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [editing, setEditing] = useState(false)
  const navigate = useNavigate()

  useEffect(() => {
    if (!decodedTitle) return
    setLoading(true)
    setError(null)
    setEditing(false)
    getPage(decodedTitle)
      .then(setData)
      .catch((err) => setError(err.message))
      .finally(() => setLoading(false))
  }, [decodedTitle])

  if (loading) {
    return <div className="page-loading">Loading...</div>
  }
  if (error || !data) {
    return <div className="page-error">Page not found</div>
  }

  const { page, backlinks } = data
  const metadata = page.metadata
  const metaKeys = Object.keys(metadata)

  async function handleToggleBookmark() {
    if (!data) return
    const updated = await toggleBookmark(data.page.id)
    setData({
      ...data,
      page: { ...data.page, bookmarked: updated.bookmarked },
    })
  }

  async function handleDelete() {
    if (!data) return
    if (!window.confirm(`Delete "${data.page.title}"? This cannot be undone.`)) return
    try {
      await deletePage(data.page.id)
      navigate('/')
    } catch {
      // ignore
    }
  }

  return (
    <div className="page-view">
      <div className="page-header">
        <h1 className="page-title">{page.title}</h1>
        <button
          className={`mode-btn ${editing ? 'active' : ''}`}
          onClick={() => setEditing(!editing)}
          title={editing ? 'Switch to read mode' : 'Switch to edit mode'}
        >
          {editing ? 'Reading' : 'Edit'}
        </button>
        <button
          className={`bookmark-btn ${page.bookmarked ? 'bookmarked' : ''}`}
          onClick={handleToggleBookmark}
          title={page.bookmarked ? 'Remove bookmark' : 'Add bookmark'}
        >
          {page.bookmarked ? '\u2605' : '\u2606'}
        </button>
        <button
          className="delete-btn"
          onClick={handleDelete}
          title="Delete page"
        >
          Delete
        </button>
      </div>

      {metaKeys.length > 0 && (
        <div className="page-metadata">
          {metaKeys.map((key) => (
            <div key={key} className="meta-row">
              <span className="meta-key">{key}</span>
              <span className="meta-value">
                {renderMetaValue(metadata[key], navigate)}
              </span>
            </div>
          ))}
        </div>
      )}

      {editing ? (
        <BlockEditor pageId={page.id} blocks={page.blocks} />
      ) : (
        <ReadView blocks={page.blocks} onEdit={() => setEditing(true)} />
      )}
      <Backlinks backlinks={backlinks} />
    </div>
  )
}

function renderMetaValue(value: string, navigate: (path: string) => void) {
  // Parse [[links]] in metadata values
  const parts = value.split(/(\[\[[^\]]+\]\])/)
  return parts.map((part, i) => {
    const match = part.match(/^\[\[(.+)\]\]$/)
    if (match) {
      return (
        <span
          key={i}
          className="meta-link"
          onClick={() => navigate(`/page/${encodeURIComponent(match[1])}`)}
        >
          {match[1]}
        </span>
      )
    }
    return <span key={i}>{part}</span>
  })
}
