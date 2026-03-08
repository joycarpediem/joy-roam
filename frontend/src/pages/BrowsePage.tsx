import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { getBrowseList } from '../lib/api'
import type { BrowseItem } from '../lib/api'
import { useDebounce } from '../hooks/useDebounce'

export function BrowsePage() {
  const [query, setQuery] = useState('')
  const [items, setItems] = useState<BrowseItem[]>([])
  const [loading, setLoading] = useState(true)
  const debouncedQuery = useDebounce(query, 200)
  const navigate = useNavigate()

  useEffect(() => {
    setLoading(true)
    getBrowseList(debouncedQuery || undefined)
      .then(setItems)
      .catch(() => setItems([]))
      .finally(() => setLoading(false))
  }, [debouncedQuery])

  return (
    <div className="browse-page">
      <h1 className="browse-title">Browse</h1>
      <input
        className="browse-search"
        type="text"
        placeholder="Filter pages and tags..."
        value={query}
        onChange={(e) => setQuery(e.target.value)}
      />

      {loading ? (
        <div className="browse-loading">Loading...</div>
      ) : items.length === 0 ? (
        <div className="browse-empty">No results</div>
      ) : (
        <div className="browse-list">
          {items.map((item, i) => (
            <div
              key={`${item.item_type}-${item.title}-${i}`}
              className="browse-item"
              onClick={() => navigate(`/page/${encodeURIComponent(item.title)}`)}
            >
              <div className="browse-item-left">
                <span className={`browse-type-badge ${item.item_type}`}>
                  {item.item_type === 'tag' ? '#' : ''}
                </span>
                <span className="browse-item-title">{item.title}</span>
              </div>
              <div className="browse-item-right">
                <span className="browse-ref-count">
                  {item.ref_count} ref{item.ref_count !== 1 ? 's' : ''}
                </span>
                {item.last_ref_date && (
                  <span className="browse-last-ref">
                    {new Date(item.last_ref_date).toLocaleDateString()}
                  </span>
                )}
              </div>
            </div>
          ))}
        </div>
      )}

    </div>
  )
}
