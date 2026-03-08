# Joy-Roam: High-Level Design

## 1. Problem Statement

Roam Research is a linked note-taking tool with a recurring subscription cost. The user has ~805 markdown files exported from Roam (276 with content, 529 empty placeholders) spanning daily journals, topic pages, book highlights, and personal notes.

The core value of Roam is **bidirectional linking**: writing `[[Python]]` in a daily note automatically creates a backlink from the Python page back to that daily note. This lets you aggregate everything you've ever written about a topic across hundreds of entries.

**The user needs:** A lightweight, local, free alternative that preserves this linked journaling workflow without the subscription cost.

## 2. Requirements

### Functional Requirements

| # | Requirement | Priority |
|---|-------------|----------|
| F1 | Import existing Roam markdown files into a structured database | Must |
| F2 | Extract `[[wiki-links]]` and build a bidirectional link graph | Must |
| F3 | **Block-level backlink aggregation** — when viewing a topic page, show only the relevant bullet and its children from each linking page, not the entire page | Must |
| F4 | Extract `#hashtags` as tags for filtering/browsing | Must |
| F5 | Extract `Key:: value` metadata pairs (Author, Category, URL, etc.) | Must |
| F6 | Full-text search across all pages | Must |
| F7 | Page CRUD — create, read, update, delete pages | Must |
| F8 | **Bookmark pages** — mark key topics/pages for quick access | Must |
| F9 | Version history — every edit saves a revision snapshot | Must |
| F10 | Handle Roam-specific markers: `{{[[TODO]]}}`, `{{[[DONE]]}}`, embeds | Should |
| F11 | Web UI for browsing, editing, and searching | Must (Phase 3) |
| F12 | Daily notes journal feed — infinite scroll, editable inline | Must (Phase 3) |
| F13 | Block-level CRUD — create, edit, move, delete individual blocks with auto-save | Must (Phase 2) |
| F14 | `[[link]]` autocomplete — suggest pages as user types `[[` | Must (Phase 3) |
| F15 | Browse view — searchable list of all pages + hashtags with reference counts and last reference date | Must (Phase 3) |
| F16 | Sidebar — collapsible panel with Favourites, Recent, and Browse navigation | Must (Phase 3) |
| F17 | Slash commands — `/heading`, `/todo`, etc. in block editor | Must (Phase 3) |

### Non-Functional Requirements

| # | Requirement | Detail |
|---|-------------|--------|
| N1 | **Data safety** | No data loss under any circumstance. DB backups, WAL mode, transactions, integrity checks |
| N2 | **Local-only** | Runs entirely on the user's machine. No cloud, no external services |
| N3 | **Lightweight** | Minimal server-side dependencies. SQLite, not Postgres. No Docker required |
| N4 | **Incremental** | Built phase by phase, testable at each stage |
| N5 | **No data in git** | DB, backups, and markdown source files are all gitignored |

## 3. Solution Overview

### Architecture

```
Roam markdown (mds/) ── one-time seed
        |
        v
    Import script ── parses Roam markdown, understands bullet nesting
        |
        v
  SQLite DB (primary data store)
  +-- pages            (title, content, bookmarked, timestamps)
  +-- blocks           (per-bullet content, parent-child tree)
  +-- links            (source block -> target page title)
  +-- tags             (page-level tags)
  +-- metadata         (key::value pairs)
  +-- page_revisions   (full content snapshots on each edit)
  +-- pages_fts        (full-text search index)
        |
        v
  FastAPI API ── block CRUD, page ops, search, backlinks (Phase 2)
        |
        v
  React Frontend ── BlockNote editor, journal feed, search, browse (Phase 3)
  (Vite build → static files served by FastAPI in production)
```

### Key Design Decision: Blocks as Source of Truth

In Phase 1, `pages.content` (raw markdown) was the source of truth, and blocks were derived from parsing it. Starting in Phase 2, **blocks are the source of truth** for structure and content. The frontend edits blocks directly (auto-save on each change), and `pages.content` becomes a derived/cached field rebuilt from the block tree. This keeps FTS and export working while enabling granular real-time editing.

### Key Design Decision: Block-Level Storage

Roam's content is structured as nested bullet trees. A daily note might contain:

```markdown
- Read about [[Iran]] war escalation
    - Sanctions impact on oil prices
- Worked on [[Python]] project
    - Refactored the parser module
    - Fixed bug in [[SQLite]] queries
```

If we store content only at the page level, querying backlinks for `[[Python]]` would return the entire page — including irrelevant Iran war content.

**Solution:** Store content at the **block level**. Each bullet is a row in a `blocks` table with a parent reference. Links point from a block (not a page) to a target. When aggregating backlinks for "Python", we return only the block "Worked on [[Python]] project" and its children — not the whole page.

This mirrors how Roam actually works internally and is what makes the backlink aggregation useful.

### Data Safety Strategy

1. **SQLite WAL mode** — crash-safe writes, concurrent reads
2. **Transactions** — all multi-step operations are atomic
3. **Page revisions** — every edit snapshots the previous content before overwriting
4. **DB backups** — timestamped copies of the `.db` file to `backups/`
5. **Backup on startup** — automatic backup each time the app starts
6. **Integrity checks** — `PRAGMA integrity_check` on startup
7. **`.gitignore`** — DB, backups, and `mds/` excluded from version control

## 4. Roam Markdown Format

Patterns observed in the actual export:

| Pattern | Example | Frequency |
|---------|---------|-----------|
| Wiki-links | `[[The Nutmeg's Curse (highlights)]]` | ~699 across 237 files |
| Hashtags | `#books`, `#MyThesis`, `#doubt` | Common |
| Metadata | `Author:: [[Abhijit Banerjee]]` | In highlight pages |
| TODO/DONE | `{{[[DONE]]}} See if resources...` | Scattered |
| Embeds | `{{pdf: https://...}}` | Occasional |
| Indentation | 4-space nested bullets | Universal |
| Bold notes | `**Note**: comment` | In highlights |
| Images | `![](https://firebase...)` | In topic pages |
| Daily notes | `November 1st, 2021.md` | 413 files |
| Highlight pages | `Poor Economics (highlights).md` | ~50 files |

## 5. Phasing

| Phase | Scope | Deliverable |
|-------|-------|-------------|
| **1 (done)** | Parser + Database + Import + CLI | Import Roam export, query via Python REPL |
| **2 (done)** | FastAPI API + DB evolution | Block-level CRUD, REST endpoints, auto-save support |
| **3 (done)** | React Frontend | BlockNote editor, journal feed, search, browse, sidebar, Notion-style polish |
| **R (current)** | Refactoring | Deduplicate block tree queries, extract shared utilities, fixture consolidation |
| **4** | Polish | Graph view, tag browser, keyboard shortcuts |

## 6. What Is NOT In Scope

- Markdown file export (DB is the source of truth; backups are DB copies)
- Cloud sync or multi-device access
- Real-time collaboration
- Mobile app
- Automatic markdown round-tripping (import is one-time)
- Empty placeholder pages — the 529 empty files from Roam export are skipped during import. `links.target_title` handles references to pages that don't exist in the DB.
