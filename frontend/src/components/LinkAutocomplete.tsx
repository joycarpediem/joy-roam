import { useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { autocompletePages } from '../lib/api'

/**
 * Standalone autocomplete overlay for [[wiki-links]].
 * Listens for [[ typed in any contenteditable, shows suggestions,
 * and inserts the selected page title.
 */
export function LinkAutocomplete() {
  const [active, setActive] = useState(false)
  const [query, setQuery] = useState('')
  const [results, setResults] = useState<string[]>([])
  const [selectedIndex, setSelectedIndex] = useState(0)
  const [position, setPosition] = useState({ top: 0, left: 0 })
  const containerRef = useRef<HTMLDivElement>(null)
  const navigate = useNavigate()

  // Listen for [[ in any editable area
  useEffect(() => {
    function handleInput(e: Event) {
      const target = e.target as HTMLElement
      if (!target.isContentEditable) return

      const sel = window.getSelection()
      if (!sel || sel.rangeCount === 0) return

      const range = sel.getRangeAt(0)
      const textNode = range.startContainer
      if (textNode.nodeType !== Node.TEXT_NODE) return

      const text = textNode.textContent ?? ''
      const offset = range.startOffset

      // Look for [[ before cursor
      const before = text.slice(0, offset)
      const bracketIdx = before.lastIndexOf('[[')

      if (bracketIdx >= 0) {
        const afterBrackets = before.slice(bracketIdx + 2)
        // If there's a ]] already, autocomplete is done
        if (afterBrackets.includes(']]')) {
          setActive(false)
          return
        }
        setQuery(afterBrackets)
        setActive(true)

        // Position the dropdown near the cursor
        const rect = range.getBoundingClientRect()
        setPosition({ top: rect.bottom + 4, left: rect.left })
      } else {
        setActive(false)
      }
    }

    document.addEventListener('input', handleInput)
    return () => document.removeEventListener('input', handleInput)
  }, [])

  // Fetch suggestions
  useEffect(() => {
    if (!active || !query) {
      setResults([])
      return
    }
    autocompletePages(query).then((r) => {
      setResults(r)
      setSelectedIndex(0)
    }).catch(() => setResults([]))
  }, [active, query])

  // Keyboard navigation
  useEffect(() => {
    if (!active) return

    function handleKeyDown(e: KeyboardEvent) {
      if (e.key === 'ArrowDown') {
        e.preventDefault()
        setSelectedIndex((i) => Math.min(i + 1, results.length - 1))
      } else if (e.key === 'ArrowUp') {
        e.preventDefault()
        setSelectedIndex((i) => Math.max(i - 1, 0))
      } else if (e.key === 'Enter' && results.length > 0) {
        e.preventDefault()
        insertSelection(results[selectedIndex])
      } else if (e.key === 'Escape') {
        setActive(false)
      }
    }

    document.addEventListener('keydown', handleKeyDown, true)
    return () => document.removeEventListener('keydown', handleKeyDown, true)
  }, [active, results, selectedIndex])

  function insertSelection(title: string) {
    const sel = window.getSelection()
    if (!sel || sel.rangeCount === 0) return

    const range = sel.getRangeAt(0)
    const textNode = range.startContainer
    if (textNode.nodeType !== Node.TEXT_NODE) return

    const text = textNode.textContent ?? ''
    const offset = range.startOffset
    const before = text.slice(0, offset)
    const bracketIdx = before.lastIndexOf('[[')

    if (bracketIdx >= 0) {
      // Replace from [[ to cursor with [[title]]
      const after = text.slice(offset)
      textNode.textContent = text.slice(0, bracketIdx) + `[[${title}]]` + after
      // Move cursor after ]]
      const newOffset = bracketIdx + title.length + 4
      range.setStart(textNode, newOffset)
      range.setEnd(textNode, newOffset)
      sel.removeAllRanges()
      sel.addRange(range)

      // Trigger input event so BlockNote picks up the change
      const inputEvent = new Event('input', { bubbles: true })
      textNode.parentElement?.dispatchEvent(inputEvent)
    }

    setActive(false)
  }

  // Click on tags in rendered content -> navigate
  useEffect(() => {
    function handleClick(e: MouseEvent) {
      const target = e.target as HTMLElement
      if (target.classList.contains('backlink-tag')) {
        const tag = target.textContent?.replace(/^#/, '')
        if (tag) {
          e.preventDefault()
          navigate(`/page/${encodeURIComponent(tag)}`)
        }
      }
    }
    document.addEventListener('click', handleClick)
    return () => document.removeEventListener('click', handleClick)
  }, [navigate])

  if (!active || results.length === 0) return null

  return (
    <div
      ref={containerRef}
      className="link-autocomplete"
      style={{ top: position.top, left: position.left }}
    >
      {results.map((title, i) => (
        <div
          key={title}
          className={`link-ac-item ${i === selectedIndex ? 'selected' : ''}`}
          onMouseDown={(e) => {
            e.preventDefault()
            insertSelection(title)
          }}
          onMouseEnter={() => setSelectedIndex(i)}
        >
          {title}
        </div>
      ))}

    </div>
  )
}
