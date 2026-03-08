import { useEffect, useMemo, useRef } from 'react'
import type { Block, PartialBlock } from '@blocknote/core'
import { useCreateBlockNote } from '@blocknote/react'
import { BlockNoteView } from '@blocknote/mantine'
import '@blocknote/mantine/style.css'
import { updateBlock, createBlock } from '../lib/api'
import type { BlockResponse } from '../lib/api'

interface BlockEditorProps {
  pageId: number
  blocks: BlockResponse[]
  readOnly?: boolean
}

/** Convert our API blocks to BlockNote format */
function apiBlocksToEditorBlocks(blocks: BlockResponse[]): PartialBlock[] {
  if (blocks.length === 0) {
    return [{ type: 'paragraph' as const, content: '' }]
  }
  return blocks.map((b) => ({
    id: String(b.id),
    type: 'paragraph' as const,
    content: b.content || '',
    children: b.children.length > 0 ? apiBlocksToEditorBlocks(b.children) : [],
  }))
}

export function BlockEditor({ pageId, blocks, readOnly = false }: BlockEditorProps) {
  const initialBlocks = useMemo(() => apiBlocksToEditorBlocks(blocks), [blocks])
  const saveTimerRef = useRef<ReturnType<typeof setTimeout>>(undefined)
  const pendingChanges = useRef<Map<string, { content: string; order: number }>>(new Map())
  // Maps BlockNote IDs to API numeric IDs. For blocks loaded from API,
  // the BlockNote ID is already the stringified API ID.
  const idMap = useRef<Map<string, number>>(new Map())

  // Populate idMap from initial API blocks
  useMemo(() => {
    idMap.current.clear()
    function collectIds(blks: BlockResponse[]) {
      for (const b of blks) {
        idMap.current.set(String(b.id), b.id)
        collectIds(b.children)
      }
    }
    collectIds(blocks)
  }, [blocks])

  const editor = useCreateBlockNote({ initialContent: initialBlocks })

  // Auto-save: debounced
  useEffect(() => {
    if (readOnly) return

    const unsubscribe = editor.onChange(() => {
      const editorBlocks = editor.document

      for (let i = 0; i < editorBlocks.length; i++) {
        const block = editorBlocks[i]
        const content = extractTextContent(block)
        pendingChanges.current.set(block.id, { content, order: i })
      }

      if (saveTimerRef.current) clearTimeout(saveTimerRef.current)
      saveTimerRef.current = setTimeout(() => flushChanges(), 500)
    })

    return unsubscribe
  }, [editor, readOnly, pageId])

  async function flushChanges() {
    const changes = new Map(pendingChanges.current)
    pendingChanges.current.clear()

    for (const [bnId, { content, order }] of changes) {
      try {
        const apiId = idMap.current.get(bnId)
        if (apiId !== undefined) {
          await updateBlock(apiId, content)
        } else {
          const created = await createBlock(pageId, content, null, order)
          // Map this BlockNote UUID to the API ID so future edits update, not create
          idMap.current.set(bnId, created.id)
        }
      } catch {
        // Silently skip failed saves
      }
    }
  }

  return (
    <div className="block-editor">
      <BlockNoteView editor={editor} editable={!readOnly} theme="light" />
    </div>
  )
}

function extractTextContent(block: Block): string {
  const content = block.content
  if (!content) return ''
  if (typeof content === 'string') return content
  if (Array.isArray(content)) {
    // BlockNote InlineContent array — each item may have a .text property
    // eslint-disable-next-line @typescript-eslint/no-explicit-any
    return (content as any[])
      .map((item: any) => (typeof item === 'string' ? item : item?.text ?? ''))
      .join('')
  }
  return ''
}
