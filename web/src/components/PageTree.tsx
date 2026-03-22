import { useState } from 'react'
import type { LineageNode } from '../types'
import type { Indexes } from '../App'

type Props = {
  pages: LineageNode[]
  indexes: Indexes
  selectedPageId: string | null
  selectedWidgetId: string | null
  onSelectPage: (id: string) => void
  onSelectWidget: (id: string) => void
}

function getWidgetsForPage(pageId: string, indexes: Indexes): LineageNode[] {
  const { nodeById, edgesBySource } = indexes
  return (edgesBySource.get(pageId) ?? [])
    .filter((e) => e.relation === 'contains')
    .map((e) => nodeById.get(e.target))
    .filter((n): n is LineageNode => n !== undefined)
}


export default function PageTree({
  pages,
  indexes,
  selectedPageId,
  selectedWidgetId,
  onSelectPage,
  onSelectWidget,
}: Props) {
  const [expanded, setExpanded] = useState<Set<string>>(
    new Set(selectedPageId ? [selectedPageId] : []),
  )

  function toggleExpand(id: string) {
    setExpanded((prev) => {
      const next = new Set(prev)
      if (next.has(id)) next.delete(id)
      else next.add(id)
      return next
    })
  }

  function handlePageClick(id: string) {
    onSelectPage(id)
    if (!expanded.has(id)) {
      setExpanded((prev) => new Set([...prev, id]))
    }
  }

  return (
    <div className="page-tree">
      <div className="tree-header">Pages</div>
      <ul className="tree-list">
        {pages.map((page) => {
          const widgets = getWidgetsForPage(page.id, indexes)
          const isExpanded = expanded.has(page.id)
          const isSelected = selectedPageId === page.id

          return (
            <li key={page.id} className="tree-page-item">
              <button
                className={`tree-page-btn${isSelected ? ' selected' : ''}`}
                onClick={() => handlePageClick(page.id)}
              >
                <span
                  className="tree-expand-icon"
                  onClick={(e) => {
                    e.stopPropagation()
                    toggleExpand(page.id)
                  }}
                >
                  {widgets.length > 0 ? (isExpanded ? '▾' : '▸') : '·'}
                </span>
                <span className="tree-page-label">{page.label}</span>
                <span className="tree-count">{widgets.length}</span>
              </button>

              {isExpanded && widgets.length > 0 && (
                <ul className="tree-widget-list">
                  {widgets.map((w) => (
                    <li key={w.id}>
                      <button
                        className={`tree-widget-btn${selectedWidgetId === w.id ? ' selected' : ''}`}
                        onClick={() => {
                          onSelectPage(page.id)
                          onSelectWidget(w.id)
                        }}
                      >
                        <span className="widget-dot" />
                        {w.label}
                      </button>
                    </li>
                  ))}
                </ul>
              )}
            </li>
          )
        })}
      </ul>

      <div className="tree-footer">
        <span className="tree-footer-hint">Click page to expand widgets</span>
      </div>
    </div>
  )
}
