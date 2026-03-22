import { useEffect, useMemo, useState } from 'react'
import type { LineageEdge, LineageGraphData, LineageNode } from './types'
import PageTree from './components/PageTree'
import ConnectionDetail from './components/ConnectionDetail'

export type Indexes = {
  nodeById: Map<string, LineageNode>
  edgesBySource: Map<string, LineageEdge[]>
}

function buildIndexes(data: LineageGraphData): Indexes {
  const nodeById = new Map<string, LineageNode>()
  for (const n of data.nodes) nodeById.set(n.id, n)

  const edgesBySource = new Map<string, LineageEdge[]>()
  for (const e of data.edges) {
    const arr = edgesBySource.get(e.source) ?? []
    arr.push(e)
    edgesBySource.set(e.source, arr)
  }

  return { nodeById, edgesBySource }
}

function useGraphData() {
  const [data, setData] = useState<LineageGraphData | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    fetch('/graph.json')
      .then((r) => {
        if (!r.ok) throw new Error(`HTTP ${r.status}`)
        return r.json() as Promise<LineageGraphData>
      })
      .then(setData)
      .catch((e: unknown) => setError(String(e)))
  }, [])

  return { data, error }
}

export default function App() {
  const { data, error } = useGraphData()
  const [selectedPageId, setSelectedPageId] = useState<string | null>(null)
  const [selectedWidgetId, setSelectedWidgetId] = useState<string | null>(null)

  const indexes = useMemo(() => (data ? buildIndexes(data) : null), [data])
  const pages = useMemo(() => data?.nodes.filter((n) => n.type === 'page') ?? [], [data])

  useEffect(() => {
    if (pages.length > 0 && !selectedPageId) {
      setSelectedPageId(pages[0].id)
    }
  }, [pages, selectedPageId])

  if (error) {
    return (
      <div className="app" style={{ alignItems: 'center', justifyContent: 'center' }}>
        <p style={{ color: '#f87171', padding: '2rem' }}>
          Failed to load graph.json: {error}
          <br />
          <small>
            Run <code>python -m scripts.generate</code> first.
          </small>
        </p>
      </div>
    )
  }

  if (!data || !indexes) {
    return (
      <div className="app" style={{ alignItems: 'center', justifyContent: 'center' }}>
        <p style={{ color: '#7c8db5', padding: '2rem' }}>Loading lineage graph…</p>
      </div>
    )
  }

  return (
    <div className="app">
      <header className="header">
        <h1>Dashboard Lineage</h1>
        <span className="subtitle">
          {pages.length} pages · {data.nodes.filter((n) => n.type === 'widget').length} widgets ·{' '}
          {data.nodes.filter((n) => n.type === 'endpoint').length} endpoints
        </span>
      </header>

      <div className="main">
        <aside className="page-tree-panel">
          <PageTree
            pages={pages}
            indexes={indexes}
            selectedPageId={selectedPageId}
            selectedWidgetId={selectedWidgetId}
            onSelectPage={(id) => {
              setSelectedPageId(id)
              setSelectedWidgetId(null)
            }}
            onSelectWidget={setSelectedWidgetId}
          />
        </aside>

        <div className="detail-area">
          {selectedPageId && (
            <ConnectionDetail
              data={data}
              indexes={indexes}
              selectedPageId={selectedPageId}
              selectedWidgetId={selectedWidgetId}
            />
          )}
        </div>
      </div>
    </div>
  )
}
