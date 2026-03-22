export type NodeType =
  | 'page'
  | 'widget'
  | 'endpoint'
  | 'api_field'
  | 'db_table'
  | 'db_view'
  | 'db_column'
  | 'etl_stage'

export type EdgeRelation =
  | 'contains'
  | 'calls'
  | 'returns'
  | 'reads_from'
  | 'writes_to'
  | 'derived_from'
  | 'has_column'

export type LineageNode = {
  id: string
  type: NodeType
  label: string
  metadata: Record<string, unknown>
}

export type LineageEdge = {
  source: string
  target: string
  relation: EdgeRelation
  metadata: Record<string, unknown>
}

export type LineageGraphData = {
  nodes: LineageNode[]
  edges: LineageEdge[]
}

export type Finding = {
  rule_id: string
  severity: 'error' | 'warning' | 'info'
  message: string
  affected_nodes: string[]
  suggestion: string
}
