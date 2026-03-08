import { Link } from 'react-router-dom'
import type { BlockResponse } from '../lib/api'

interface ReadViewProps {
  blocks: BlockResponse[]
  onEdit: () => void
}

/** Read-only rendered view of blocks with clickable [[links]] and #tags */
export function ReadView({ blocks, onEdit }: ReadViewProps) {
  return (
    <div className="read-view" onDoubleClick={onEdit}>
      {blocks.length === 0 ? (
        <div className="read-view-empty" onClick={onEdit}>
          Empty page — click to edit
        </div>
      ) : (
        blocks.map((block) => <BlockItem key={block.id} block={block} />)
      )}

    </div>
  )
}

function BlockItem({ block }: { block: BlockResponse }) {
  return (
    <div>
      <div className="read-view-block">
        {renderInlineContent(block.content)}
      </div>
      {block.children.length > 0 && (
        <div className="read-view-children">
          {block.children.map((child) => (
            <BlockItem key={child.id} block={child} />
          ))}
        </div>
      )}
    </div>
  )
}

/** Parse text for [[wiki-links]] and #tags, return React elements */
function renderInlineContent(text: string) {
  // Match [[links]] and #tags (word characters, hyphens, no trailing punctuation)
  const parts = text.split(/(\[\[[^\]]+\]\]|#[A-Za-z][\w-]*)/)
  return parts.map((part, i) => {
    const linkMatch = part.match(/^\[\[(.+)\]\]$/)
    if (linkMatch) {
      return (
        <Link
          key={i}
          to={`/page/${encodeURIComponent(linkMatch[1])}`}
          className="wiki-link"
        >
          [[{linkMatch[1]}]]
        </Link>
      )
    }
    const tagMatch = part.match(/^#([A-Za-z][\w-]*)$/)
    if (tagMatch) {
      return (
        <Link
          key={i}
          to={`/page/${encodeURIComponent(tagMatch[1])}`}
          className="hash-tag"
        >
          #{tagMatch[1]}
        </Link>
      )
    }
    return <span key={i}>{part}</span>
  })
}
