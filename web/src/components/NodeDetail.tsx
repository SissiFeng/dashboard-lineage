import type { LineageEdge, LineageNode } from '../types'
import { NODE_COLORS } from './FilterPanel'

type Props = {
  node: LineageNode | null
  edges: LineageEdge[]
  allNodes: LineageNode[]
}

export default function NodeDetail({ node, edges, allNodes }: Props) {
  if (!node) {
    return (
      <div className="node-detail">
        <p className="placeholder">Click a node to see details.</p>
      </div>
    )
  }

  const color = NODE_COLORS[node.type] ?? '#888'

  const outgoing = edges.filter((e) => e.source === node.id)
  const incoming = edges.filter((e) => e.target === node.id)

  const nodeLabel = (id: string) =>
    allNodes.find((n) => n.id === id)?.label ?? id

  return (
    <div className="node-detail">
      <h2>{node.label}</h2>
      <span className="type-badge" style={{ background: color }}>
        {node.type}
      </span>

      <table className="meta-table">
        <tbody>
          <tr>
            <td>ID</td>
            <td>
              <span className="id-pill">{node.id}</span>
            </td>
          </tr>
          {Object.entries(node.metadata).map(([k, v]) => (
            <tr key={k}>
              <td>{k}</td>
              <td>{JSON.stringify(v)}</td>
            </tr>
          ))}
        </tbody>
      </table>

      {incoming.length > 0 && (
        <>
          <div className="section-title">Incoming ({incoming.length})</div>
          {incoming.map((e, i) => (
            <span key={i} className="id-pill">
              {e.relation} ← {nodeLabel(e.source)}
            </span>
          ))}
        </>
      )}

      {outgoing.length > 0 && (
        <>
          <div className="section-title">Outgoing ({outgoing.length})</div>
          {outgoing.map((e, i) => (
            <span key={i} className="id-pill">
              {e.relation} → {nodeLabel(e.target)}
            </span>
          ))}
        </>
      )}
    </div>
  )
}
