import { useNavigate } from 'react-router-dom'
import type { BacklinkResponse, BlockResponse } from '../lib/api'

interface BacklinksProps {
  backlinks: BacklinkResponse[]
}

function renderBlockContent(content: string, navigate: (path: string) => void) {
  // Parse [[links]] and make them clickable
  const parts = content.split(/(\[\[[^\]]+\]\])/)
  return parts.map((part, i) => {
    const linkMatch = part.match(/^\[\[(.+)\]\]$/)
    if (linkMatch) {
      const title = linkMatch[1]
      return (
        <span
          key={i}
          className="backlink-wikilink"
          onClick={(e) => {
            e.stopPropagation()
            navigate(`/page/${encodeURIComponent(title)}`)
          }}
        >
          {title}
        </span>
      )
    }
    // Parse #tags
    const tagParts = part.split(/(#\w+)/)
    return tagParts.map((tp, j) => {
      if (tp.match(/^#\w+$/)) {
        const tag = tp.slice(1)
        return (
          <span
            key={`${i}-${j}`}
            className="backlink-tag"
            onClick={(e) => {
              e.stopPropagation()
              navigate(`/page/${encodeURIComponent(tag)}`)
            }}
          >
            {tp}
          </span>
        )
      }
      return <span key={`${i}-${j}`}>{tp}</span>
    })
  })
}

function renderChildren(children: BlockResponse[], navigate: (path: string) => void, depth = 1) {
  return children.map((child) => (
    <div key={child.id} className="backlink-child" style={{ marginLeft: depth * 16 }}>
      <span className="backlink-bullet">-</span>
      {renderBlockContent(child.content, navigate)}
      {child.children.length > 0 && renderChildren(child.children, navigate, depth + 1)}
    </div>
  ))
}

export function Backlinks({ backlinks }: BacklinksProps) {
  const navigate = useNavigate()

  if (backlinks.length === 0) return null

  return (
    <div className="backlinks">
      <h3 className="backlinks-title">
        {backlinks.length} Backlink{backlinks.length !== 1 ? 's' : ''}
      </h3>
      {backlinks.map((bl, i) => (
        <div key={i} className="backlink-card">
          <div
            className="backlink-source"
            onClick={() => navigate(`/page/${encodeURIComponent(bl.source_page)}`)}
          >
            {bl.source_page}
          </div>
          <div className="backlink-content">
            <span className="backlink-bullet">-</span>
            {renderBlockContent(bl.block_content, navigate)}
          </div>
          {bl.children.length > 0 && renderChildren(bl.children, navigate)}
        </div>
      ))}

    </div>
  )
}
