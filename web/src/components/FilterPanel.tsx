import type { NodeType } from '../types'

const NODE_TYPES: NodeType[] = [
  'page',
  'widget',
  'endpoint',
  'api_field',
  'db_table',
  'db_view',
  'db_column',
  'etl_stage',
]

export const NODE_COLORS: Record<NodeType, string> = {
  page: '#7c3aed',
  widget: '#2563eb',
  endpoint: '#0891b2',
  api_field: '#0d9488',
  db_table: '#d97706',
  db_view: '#b45309',
  db_column: '#78350f',
  etl_stage: '#16a34a',
}

type Props = {
  visible: Set<NodeType>
  onToggle: (t: NodeType) => void
}

export default function FilterPanel({ visible, onToggle }: Props) {
  return (
    <div className="filter-panel">
      <h2>Node types</h2>
      <div className="filter-row">
        {NODE_TYPES.map((t) => (
          <button
            key={t}
            className={`filter-chip ${visible.has(t) ? '' : 'off'}`}
            onClick={() => onToggle(t)}
            title={visible.has(t) ? `Hide ${t}` : `Show ${t}`}
          >
            <span className="dot" style={{ background: NODE_COLORS[t] }} />
            {t}
          </button>
        ))}
      </div>
    </div>
  )
}
