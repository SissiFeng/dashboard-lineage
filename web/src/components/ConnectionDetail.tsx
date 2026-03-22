import { useMemo } from 'react'
import type { LineageGraphData, LineageNode } from '../types'
import type { Indexes } from '../App'

// ── Data extraction helpers ──────────────────────────────────────────────────

type DbRef = { table: string; column: string }

function parseDbColumnId(id: string): DbRef | null {
  // format: "db_column:db_table:{table}:{column}"
  const parts = id.split(':')
  if (parts[0] === 'db_column' && parts[1] === 'db_table' && parts.length >= 4) {
    return { table: parts[2], column: parts[3] }
  }
  return null
}

function parseDbTableId(id: string): string | null {
  // format: "db_table:{table}"
  const parts = id.split(':')
  if (parts[0] === 'db_table' && parts.length >= 2) return parts[1]
  return null
}

type WidgetLineage = {
  widget: LineageNode
  endpoint: LineageNode | null
  endpointId: string
  dbRefs: DbRef[]
}

function buildPageLineage(pageId: string, indexes: Indexes): WidgetLineage[] {
  const { nodeById, edgesBySource } = indexes

  const widgetIds = (edgesBySource.get(pageId) ?? [])
    .filter((e) => e.relation === 'contains')
    .map((e) => e.target)

  return widgetIds.map((widgetId) => {
    const widget = nodeById.get(widgetId)!

    const endpointEdges = (edgesBySource.get(widgetId) ?? []).filter(
      (e) => e.relation === 'calls',
    )
    const endpointId = endpointEdges[0]?.target ?? ''
    const endpoint = nodeById.get(endpointId) ?? null

    // api_fields returned by this endpoint
    const apiFieldIds = (edgesBySource.get(endpointId) ?? [])
      .filter((e) => e.relation === 'returns')
      .map((e) => e.target)

    // db columns read by those api_fields
    const dbRefs: DbRef[] = []
    for (const afId of apiFieldIds) {
      for (const e of edgesBySource.get(afId) ?? []) {
        if (e.relation === 'reads_from') {
          const ref = parseDbColumnId(e.target)
          if (ref) dbRefs.push(ref)
        }
      }
    }

    return { widget, endpoint, endpointId, dbRefs }
  })
}

function buildEtlTableMap(indexes: Indexes): Map<string, string[]> {
  // table → [etl_stage labels that write to it]
  const { nodeById, edgesBySource } = indexes
  const map = new Map<string, string[]>()

  for (const [sourceId, edges] of edgesBySource) {
    const sourceNode = nodeById.get(sourceId)
    if (!sourceNode || sourceNode.type !== 'etl_stage') continue
    for (const e of edges) {
      if (e.relation === 'writes_to') {
        const table = parseDbTableId(e.target)
        if (table) {
          const arr = map.get(table) ?? []
          arr.push(sourceNode.label)
          map.set(table, arr)
        }
      }
    }
  }
  return map
}

// ── Sub-components ───────────────────────────────────────────────────────────

function DbTag({ table, column }: { table: string; column: string }) {
  return (
    <span className="db-tag" title={`${table}.${column}`}>
      <span className="db-tag-table">{table}</span>
      <span className="db-tag-column">.{column}</span>
    </span>
  )
}

function EndpointBadge({ label, missing }: { label: string; missing?: boolean }) {
  return (
    <span className={`endpoint-badge${missing ? ' missing' : ''}`}>
      {label || '—'}
    </span>
  )
}

type WidgetRowProps = {
  lineage: WidgetLineage
  isHighlighted: boolean
}

function WidgetRow({ lineage, isHighlighted }: WidgetRowProps) {
  const { widget, endpoint, dbRefs } = lineage
  const uniqueRefs = dedupRefs(dbRefs)

  return (
    <tr className={isHighlighted ? 'row-highlighted' : undefined}>
      <td className="col-widget">
        <span className="widget-name">{widget.label}</span>
        {widget.metadata.component != null && (
          <span className="widget-component">{String(widget.metadata.component)}</span>
        )}
      </td>
      <td className="col-endpoint">
        <EndpointBadge label={endpoint?.label ?? lineage.endpointId} missing={!endpoint} />
      </td>
      <td className="col-db">
        <div className="db-tag-list">
          {uniqueRefs.length === 0 ? (
            <span className="no-data">—</span>
          ) : (
            uniqueRefs.map((r, i) => <DbTag key={i} table={r.table} column={r.column} />)
          )}
        </div>
      </td>
    </tr>
  )
}

function dedupRefs(refs: DbRef[]): DbRef[] {
  const seen = new Set<string>()
  return refs.filter((r) => {
    const key = `${r.table}.${r.column}`
    if (seen.has(key)) return false
    seen.add(key)
    return true
  })
}

// ── Coverage section ─────────────────────────────────────────────────────────

type CoverageProps = {
  lineages: WidgetLineage[]
  etlTableMap: Map<string, string[]>
}

function CoverageSection({ lineages, etlTableMap }: CoverageProps) {
  const coveredTables = useMemo(() => {
    const s = new Set<string>()
    for (const l of lineages) {
      for (const r of l.dbRefs) s.add(r.table)
    }
    return s
  }, [lineages])

  const allEtlTables = [...etlTableMap.keys()].sort()
  const uncovered = allEtlTables.filter((t) => !coveredTables.has(t))
  const covered = allEtlTables.filter((t) => coveredTables.has(t))

  if (allEtlTables.length === 0) return null

  return (
    <div className="coverage-section">
      <div className="coverage-header">DB Coverage</div>

      <div className="coverage-row">
        <div className="coverage-group">
          <div className="coverage-label covered-label">
            ✓ Displayed in UI ({covered.length})
          </div>
          <div className="coverage-tags">
            {covered.length === 0 ? (
              <span className="no-data">none</span>
            ) : (
              covered.map((t) => (
                <span key={t} className="table-tag covered" title={etlTableMap.get(t)?.join(', ')}>
                  {t}
                </span>
              ))
            )}
          </div>
        </div>

        <div className="coverage-group">
          <div className="coverage-label uncovered-label">
            ✗ Not shown on this page ({uncovered.length})
          </div>
          <div className="coverage-tags">
            {uncovered.length === 0 ? (
              <span className="no-data">—</span>
            ) : (
              uncovered.map((t) => (
                <span key={t} className="table-tag uncovered" title={etlTableMap.get(t)?.join(', ')}>
                  {t}
                </span>
              ))
            )}
          </div>
        </div>
      </div>
    </div>
  )
}

// ── Main component ────────────────────────────────────────────────────────────

type Props = {
  data: LineageGraphData
  indexes: Indexes
  selectedPageId: string
  selectedWidgetId: string | null
}

export default function ConnectionDetail({
  data,
  indexes,
  selectedPageId,
  selectedWidgetId,
}: Props) {
  const page = indexes.nodeById.get(selectedPageId)
  const lineages = useMemo(
    () => buildPageLineage(selectedPageId, indexes),
    [selectedPageId, indexes],
  )
  const etlTableMap = useMemo(() => buildEtlTableMap(indexes), [indexes])

  if (!page) return null

  const displayedLineages =
    selectedWidgetId
      ? lineages.filter((l) => l.widget.id === selectedWidgetId)
      : lineages

  return (
    <div className="connection-detail">
      <div className="detail-page-header">
        <span className="page-badge">page</span>
        <h2 className="detail-page-title">{page.label}</h2>
        {page.metadata.route != null && (
          <code className="detail-route">{String(page.metadata.route)}</code>
        )}
        {selectedWidgetId && (
          <span className="widget-filter-hint">
            · showing 1 of {lineages.length} widgets
          </span>
        )}
      </div>

      <div className="detail-table-wrap">
        <table className="lineage-table">
          <thead>
            <tr>
              <th className="col-widget">Widget</th>
              <th className="col-endpoint">API Endpoint</th>
              <th className="col-db">DB Source (table.column)</th>
            </tr>
          </thead>
          <tbody>
            {displayedLineages.map((l) => (
              <WidgetRow
                key={l.widget.id}
                lineage={l}
                isHighlighted={l.widget.id === selectedWidgetId}
              />
            ))}
            {displayedLineages.length === 0 && (
              <tr>
                <td colSpan={3} className="no-data" style={{ padding: '1.5rem', textAlign: 'center' }}>
                  No widgets on this page.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>

      {!selectedWidgetId && (
        <CoverageSection lineages={lineages} etlTableMap={etlTableMap} />
      )}

      {data.nodes.length === 0 && (
        <p className="no-data" style={{ padding: '1rem' }}>
          Graph is empty. Run <code>lineage</code> CLI first.
        </p>
      )}
    </div>
  )
}
