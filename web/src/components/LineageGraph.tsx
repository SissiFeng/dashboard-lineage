import { useCallback, useMemo } from 'react'
import {
  ReactFlow,
  Background,
  Controls,
  MiniMap,
  type Node,
  type Edge,
  type NodeMouseHandler,
  BackgroundVariant,
} from '@xyflow/react'
import '@xyflow/react/dist/style.css'

import type { LineageEdge, LineageGraphData, LineageNode, NodeType } from '../types'
import { NODE_COLORS } from './FilterPanel'

// ── Layout helpers ──────────────────────────────────────────────────────────

const LAYER_ORDER: NodeType[] = [
  'etl_stage',
  'db_table',
  'db_view',
  'db_column',
  'api_field',
  'endpoint',
  'widget',
  'page',
]

const X_SPACING = 240
const Y_SPACING = 80

function layoutNodes(nodes: LineageNode[]): Map<string, { x: number; y: number }> {
  const positions = new Map<string, { x: number; y: number }>()
  const byLayer: Map<NodeType, LineageNode[]> = new Map()

  for (const n of nodes) {
    const arr = byLayer.get(n.type) ?? []
    arr.push(n)
    byLayer.set(n.type, arr)
  }

  LAYER_ORDER.forEach((layer, col) => {
    const group = byLayer.get(layer) ?? []
    group.forEach((n, row) => {
      positions.set(n.id, { x: col * X_SPACING, y: row * Y_SPACING })
    })
  })

  return positions
}

// ── Custom node ─────────────────────────────────────────────────────────────

function buildRFNodes(
  nodes: LineageNode[],
  selectedId: string | null,
): Node[] {
  const positions = layoutNodes(nodes)
  return nodes.map((n) => {
    const pos = positions.get(n.id) ?? { x: 0, y: 0 }
    const color = NODE_COLORS[n.type] ?? '#888'
    return {
      id: n.id,
      position: pos,
      data: { label: n.label },
      style: {
        background: color,
        border: selectedId === n.id ? '2px solid #6c8eff' : '1px solid rgba(255,255,255,0.15)',
        borderRadius: 6,
        color: '#fff',
        fontSize: 11,
        fontWeight: 500,
        padding: '5px 10px',
        minWidth: 90,
        textAlign: 'center' as const,
        cursor: 'pointer',
        boxShadow: selectedId === n.id ? '0 0 0 2px #6c8eff' : undefined,
      },
    }
  })
}

function buildRFEdges(edges: LineageEdge[]): Edge[] {
  return edges.map((e, i) => ({
    id: `e-${i}`,
    source: e.source,
    target: e.target,
    label: e.relation,
    style: { stroke: '#4a5280', strokeWidth: 1.5 },
    labelStyle: { fill: '#7c8db5', fontSize: 9 },
    labelBgStyle: { fill: '#1a1d27', fillOpacity: 0.8 },
  }))
}

// ── Component ───────────────────────────────────────────────────────────────

type Props = {
  data: LineageGraphData
  visibleTypes: Set<NodeType>
  selectedId: string | null
  onSelectNode: (id: string | null) => void
}

export default function LineageGraph({
  data,
  visibleTypes,
  selectedId,
  onSelectNode,
}: Props) {
  const filteredNodes = useMemo(
    () => data.nodes.filter((n) => visibleTypes.has(n.type)),
    [data.nodes, visibleTypes],
  )

  const visibleIds = useMemo(
    () => new Set(filteredNodes.map((n) => n.id)),
    [filteredNodes],
  )

  const filteredEdges = useMemo(
    () => data.edges.filter((e) => visibleIds.has(e.source) && visibleIds.has(e.target)),
    [data.edges, visibleIds],
  )

  const rfNodes = useMemo(
    () => buildRFNodes(filteredNodes, selectedId),
    [filteredNodes, selectedId],
  )

  const rfEdges = useMemo(() => buildRFEdges(filteredEdges), [filteredEdges])

  const onNodeClick: NodeMouseHandler = useCallback(
    (_evt, node) => {
      onSelectNode(node.id === selectedId ? null : node.id)
    },
    [selectedId, onSelectNode],
  )

  const onPaneClick = useCallback(() => onSelectNode(null), [onSelectNode])

  return (
    <ReactFlow
      nodes={rfNodes}
      edges={rfEdges}
      onNodeClick={onNodeClick}
      onPaneClick={onPaneClick}
      fitView
      fitViewOptions={{ padding: 0.1 }}
      minZoom={0.05}
      maxZoom={2}
      proOptions={{ hideAttribution: true }}
    >
      <Background color="#2e3248" variant={BackgroundVariant.Dots} gap={24} size={1} />
      <Controls
        style={{ background: '#1a1d27', border: '1px solid #2e3248', borderRadius: 6 }}
      />
      <MiniMap
        style={{ background: '#1a1d27', border: '1px solid #2e3248' }}
        nodeColor={(n) => (n.style?.background as string | undefined) ?? '#888'}
        maskColor="rgba(15,17,23,0.7)"
      />
    </ReactFlow>
  )
}
