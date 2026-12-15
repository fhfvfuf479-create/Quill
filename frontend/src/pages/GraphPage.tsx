import { useState, useEffect, useRef, useMemo, useCallback } from 'react'
import { call, callVoid } from '../hooks/useBackend'
import type { GraphData, GraphNode, GraphEdge } from '../types'

interface SimNode extends GraphNode {
  x: number
  y: number
  vx: number
  vy: number
}

type EdgeFilter = 'all' | 'tag' | 'semantic'

const PLATFORM_COLORS: Record<string, string> = {
  bilibili: '#FB7299',
  douyin: '#161823',
  youtube: '#FF0000',
  article: '#3B82F6',
  wechat: '#07C160',
  unknown: '#999999',
}

const WIDTH = 800
const HEIGHT = 600

export default function GraphPage() {
  const [data, setData] = useState<GraphData | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [edgeFilter, setEdgeFilter] = useState<EdgeFilter>('all')
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [hoveredId, setHoveredId] = useState<string | null>(null)
  const svgRef = useRef<SVGSVGElement>(null)

  const loadGraph = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const result = await call<GraphData>('get_graph_data')
      setData(result)
    } catch (e) {
      setError('加载图谱失败')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    loadGraph()
  }, [loadGraph])

  // Filtered edges based on edge filter
  const filteredEdges = useMemo(() => {
    if (!data) return []
    const edges = Array.isArray(data.edges) ? data.edges : []
    if (edgeFilter === 'all') return edges
    return edges.filter((e) => e.type === edgeFilter)
  }, [data, edgeFilter])

  // Set of connected node IDs to the selected/hovered node
  const highlightedNodeIds = useMemo(() => {
    const active = selectedId || hoveredId
    if (!active || !data) return null
    const ids = new Set<string>([active])
    for (const edge of filteredEdges) {
      if (edge.source === active) ids.add(edge.target)
      if (edge.target === active) ids.add(edge.source)
    }
    return ids
  }, [selectedId, hoveredId, filteredEdges, data])

  // Force-directed layout simulation
  const [simNodes, setSimNodes] = useState<SimNode[]>([])
  const animRef = useRef<number | null>(null)

  useEffect(() => {
    const nodes = Array.isArray(data?.nodes) ? data.nodes : []
    if (!nodes.length) {
      setSimNodes([])
      return
    }

    // Initialize positions in a circle
    const cx = WIDTH / 2
    const cy = HEIGHT / 2
    const radius = Math.min(WIDTH, HEIGHT) / 3
    const initial: SimNode[] = nodes.map((n, i) => {
      const angle = (i / nodes.length) * Math.PI * 2
      return {
        ...n,
        x: cx + Math.cos(angle) * radius + (Math.random() - 0.5) * 20,
        y: cy + Math.sin(angle) * radius + (Math.random() - 0.5) * 20,
        vx: 0,
        vy: 0,
      }
    })

    // Run simulation for fixed iterations
    const edgeList = filteredEdges
    const nodeById = new Map(initial.map((n) => [n.id, n]))

    const REPULSION = 8000
    const ATTRACTION = 0.02
    const DAMPING = 0.85
    const CENTER_PULL = 0.005
    const MAX_VEL = 30

    const tick = () => {
      // Repulsion (all pairs)
      for (let i = 0; i < initial.length; i++) {
        for (let j = i + 1; j < initial.length; j++) {
          const a = initial[i]
          const b = initial[j]
          const dx = b.x - a.x
          const dy = b.y - a.y
          let dist = Math.sqrt(dx * dx + dy * dy)
          if (dist < 1) dist = 1
          const force = REPULSION / (dist * dist)
          const fx = (dx / dist) * force
          const fy = (dy / dist) * force
          a.vx -= fx
          a.vy -= fy
          b.vx += fx
          b.vy += fy
        }
      }

      // Attraction (along edges)
      for (const edge of edgeList) {
        const a = nodeById.get(edge.source)
        const b = nodeById.get(edge.target)
        if (!a || !b) continue
        const dx = b.x - a.x
        const dy = b.y - a.y
        const dist = Math.sqrt(dx * dx + dy * dy) || 1
        const force = ATTRACTION * dist
        const fx = (dx / dist) * force
        const fy = (dy / dist) * force
        a.vx += fx
        a.vy += fy
        b.vx -= fx
        b.vy -= fy
      }

      // Center pull + apply velocity
      for (const n of initial) {
        n.vx += (cx - n.x) * CENTER_PULL
        n.vy += (cy - n.y) * CENTER_PULL
        n.vx *= DAMPING
        n.vy *= DAMPING
        // Clamp velocity
        n.vx = Math.max(-MAX_VEL, Math.min(MAX_VEL, n.vx))
        n.vy = Math.max(-MAX_VEL, Math.min(MAX_VEL, n.vy))
        n.x += n.vx
        n.y += n.vy
        // Keep in bounds
        n.x = Math.max(30, Math.min(WIDTH - 30, n.x))
        n.y = Math.max(30, Math.min(HEIGHT - 30, n.y))
      }
    }

    // Run for fixed iterations (synchronous)
    const ITERATIONS = 200
    for (let i = 0; i < ITERATIONS; i++) {
      tick()
    }
    setSimNodes([...initial])
  }, [data, filteredEdges])

  // Cleanup animation on unmount
  useEffect(() => {
    return () => {
      if (animRef.current) cancelAnimationFrame(animRef.current)
    }
  }, [])

  const selectedNode = useMemo(() => {
    if (!selectedId || !data) return null
    const nodes = Array.isArray(data.nodes) ? data.nodes : []
    return nodes.find((n) => n.id === selectedId) || null
  }, [selectedId, data])

  const connectedEdges = useMemo(() => {
    if (!selectedId) return []
    return filteredEdges.filter(
      (e) => e.source === selectedId || e.target === selectedId
    )
  }, [selectedId, filteredEdges])

  const handleOpenNote = (filePath: string) => {
    callVoid('open_note', filePath)
  }

  if (loading) {
    return (
      <div className="flex items-center justify-center h-full">
        <div className="text-center">
          <div className="w-10 h-10 mx-auto mb-3 border-2 border-primary border-t-transparent rounded-full animate-spin" />
          <p className="text-sm text-text-secondary">构建知识图谱中...</p>
        </div>
      </div>
    )
  }

  if (error) {
    return (
      <div className="flex items-center justify-center h-full">
        <div className="text-center">
          <p className="text-sm text-red-500 mb-3">{error}</p>
          <button
            onClick={loadGraph}
            className="px-4 py-2 bg-primary text-white rounded-lg text-sm hover:bg-primary-hover"
          >
            重试
          </button>
        </div>
      </div>
    )
  }

  const safeNodes = Array.isArray(data?.nodes) ? data!.nodes : []
  if (!safeNodes.length) {
    return (
      <div className="max-w-3xl mx-auto p-8">
        <h1 className="text-2xl font-bold text-text mb-2">知识图谱</h1>
        <div className="text-center py-20 text-text-tertiary">
          <svg className="w-16 h-16 mx-auto mb-3 opacity-40" viewBox="0 0 24 24" fill="none">
            <circle cx="6" cy="6" r="3" stroke="currentColor" strokeWidth="2" />
            <circle cx="18" cy="6" r="3" stroke="currentColor" strokeWidth="2" />
            <circle cx="12" cy="18" r="3" stroke="currentColor" strokeWidth="2" />
            <path d="M8 7l8 0M7 9l3 6M17 9l-3 6" stroke="currentColor" strokeWidth="2" />
          </svg>
          <p className="text-sm">暂无笔记，无法构建图谱</p>
        </div>
      </div>
    )
  }

  return (
    <div className="flex h-full">
      {/* Graph canvas */}
      <div className="flex-1 flex flex-col">
        {/* Header */}
        <div className="px-8 pt-8 pb-4">
          <div className="flex items-center justify-between mb-2">
            <h1 className="text-2xl font-bold text-text">知识图谱</h1>
            <div className="text-xs text-text-tertiary">
              {safeNodes.length} 节点 · {filteredEdges.length} 关联
            </div>
          </div>
          <p className="text-sm text-text-secondary mb-4">
            笔记之间的关联：实线 = 共享标签，虚线 = 语义相似
          </p>

          {/* Edge filter */}
          <div className="flex gap-2">
            {(['all', 'tag', 'semantic'] as EdgeFilter[]).map((f) => (
              <button
                key={f}
                onClick={() => setEdgeFilter(f)}
                className={`px-3 py-1.5 rounded-lg text-xs transition-colors ${
                  edgeFilter === f
                    ? 'bg-primary text-white'
                    : 'bg-surface-tertiary text-text-secondary hover:bg-primary-light'
                }`}
              >
                {f === 'all' ? '全部关联' : f === 'tag' ? '仅标签' : '仅语义'}
              </button>
            ))}
          </div>
        </div>

        {/* SVG graph */}
        <div className="flex-1 overflow-hidden px-8 pb-8">
          <div className="bg-surface border border-border rounded-2xl h-full overflow-hidden">
            <svg
              ref={svgRef}
              viewBox={`0 0 ${WIDTH} ${HEIGHT}`}
              className="w-full h-full"
              preserveAspectRatio="xMidYMid meet"
            >
              {/* Edges */}
              {filteredEdges.map((edge, idx) => {
                const a = simNodes.find((n) => n.id === edge.source)
                const b = simNodes.find((n) => n.id === edge.target)
                if (!a || !b) return null
                const isActive =
                  selectedId &&
                  (edge.source === selectedId || edge.target === selectedId)
                const isDimmed = highlightedNodeIds && !isActive
                return (
                  <line
                    key={idx}
                    x1={a.x}
                    y1={a.y}
                    x2={b.x}
                    y2={b.y}
                    stroke={edge.type === 'tag' ? '#DF6F2A' : '#999999'}
                    strokeWidth={isActive ? 2 : 1}
                    strokeOpacity={isDimmed ? 0.1 : isActive ? 0.8 : 0.4}
                    strokeDasharray={edge.type === 'semantic' ? '4 4' : undefined}
                  />
                )
              })}

              {/* Nodes */}
              {simNodes.map((node) => {
                const color = PLATFORM_COLORS[node.platform || 'unknown'] || '#999999'
                const isSelected = node.id === selectedId
                const isConnected =
                  highlightedNodeIds?.has(node.id) ?? false
                const isDimmed = highlightedNodeIds && !isConnected
                const r = isSelected ? 8 : 6
                const tags = Array.isArray(node.tags) ? node.tags : []
                return (
                  <g
                    key={node.id}
                    transform={`translate(${node.x}, ${node.y})`}
                    className="cursor-pointer"
                    onClick={() => setSelectedId(isSelected ? null : node.id)}
                    onMouseEnter={() => setHoveredId(node.id)}
                    onMouseLeave={() => setHoveredId(null)}
                    opacity={isDimmed ? 0.25 : 1}
                  >
                    <circle
                      r={r}
                      fill={color}
                      stroke={isSelected ? '#1A1A1A' : '#FFFFFF'}
                      strokeWidth={isSelected ? 2 : 1.5}
                    />
                    {(isSelected || isConnected) && (
                      <text
                        y={-r - 4}
                        textAnchor="middle"
                        fontSize="10"
                        fill="#1A1A1A"
                        className="pointer-events-none select-none"
                      >
                        {node.title.length > 12
                          ? node.title.slice(0, 12) + '...'
                          : node.title}
                      </text>
                    )}
                  </g>
                )
              })}
            </svg>
          </div>
        </div>
      </div>

      {/* Detail panel */}
      {selectedNode && (
        <div className="w-80 border-l border-border bg-surface overflow-y-auto">
          <div className="p-4 border-b border-border flex items-start justify-between gap-2">
            <h3 className="text-sm font-medium text-text flex-1">
              {selectedNode.title}
            </h3>
            <button
              onClick={() => setSelectedId(null)}
              className="text-text-tertiary hover:text-text flex-shrink-0"
            >
              <svg width="16" height="16" viewBox="0 0 24 24" fill="none">
                <path d="M6 6l12 12M18 6L6 18" stroke="currentColor" strokeWidth="2" strokeLinecap="round" />
              </svg>
            </button>
          </div>

          <div className="p-4 space-y-3 border-b border-border">
            <div>
              <p className="text-xs text-text-tertiary mb-1">平台</p>
              <p className="text-sm text-text">{selectedNode.platform || '未知'}</p>
            </div>
            <div>
              <p className="text-xs text-text-tertiary mb-1">修改时间</p>
              <p className="text-sm text-text">
                {new Date(selectedNode.modified_time * 1000).toLocaleString('zh-CN')}
              </p>
            </div>
            {Array.isArray(selectedNode.tags) && selectedNode.tags.length > 0 && (
              <div>
                <p className="text-xs text-text-tertiary mb-1">标签</p>
                <div className="flex flex-wrap gap-1">
                  {selectedNode.tags.map((tag) => (
                    <span
                      key={tag}
                      className="text-xs text-primary bg-primary-light px-1.5 py-0.5 rounded"
                    >
                      #{tag}
                    </span>
                  ))}
                </div>
              </div>
            )}
            <button
              onClick={() => handleOpenNote(selectedNode.id)}
              className="w-full px-3 py-2 bg-primary text-white rounded-lg text-xs hover:bg-primary-hover"
            >
              打开笔记
            </button>
          </div>

          {/* Connected notes */}
          <div className="p-4">
            <p className="text-xs text-text-tertiary mb-2">
              关联笔记 ({connectedEdges.length})
            </p>
            {connectedEdges.length === 0 ? (
              <p className="text-xs text-text-tertiary">无关联笔记</p>
            ) : (
              <div className="space-y-2">
                {connectedEdges.map((edge, idx) => {
                  const otherId =
                    edge.source === selectedNode.id ? edge.target : edge.source
                  const other = data.nodes.find((n) => n.id === otherId)
                  if (!other) return null
                  return (
                    <button
                      key={idx}
                      onClick={() => setSelectedId(otherId)}
                      className="w-full text-left p-2 rounded-lg hover:bg-surface-tertiary transition-colors"
                    >
                      <p className="text-xs font-medium text-text truncate">
                        {other.title}
                      </p>
                      <p className="text-xs text-text-tertiary mt-0.5">
                        {edge.type === 'tag'
                          ? `共享 ${edge.shared_tags?.length || 0} 个标签`
                          : `语义相似度 ${(edge.weight * 100).toFixed(0)}%`}
                      </p>
                    </button>
                  )
                })}
              </div>
            )}
          </div>
        </div>
      )}

      {/* Legend (when nothing selected) */}
      {!selectedNode && (
        <div className="w-72 border-l border-border bg-surface p-4">
          <h3 className="text-sm font-medium text-text mb-3">图例</h3>
          <div className="space-y-3">
            <div>
              <p className="text-xs text-text-tertiary mb-2">节点颜色（平台）</p>
              <div className="space-y-1.5">
                {Object.entries(PLATFORM_COLORS).map(([platform, color]) => {
                  const count = safeNodes.filter(
                    (n) => (n.platform || 'unknown') === platform
                  ).length
                  if (count === 0) return null
                  return (
                    <div key={platform} className="flex items-center gap-2">
                      <span
                        className="w-3 h-3 rounded-full"
                        style={{ background: color }}
                      />
                      <span className="text-xs text-text-secondary">
                        {platform} ({count})
                      </span>
                    </div>
                  )
                })}
              </div>
            </div>
            <div>
              <p className="text-xs text-text-tertiary mb-2">关联类型</p>
              <div className="space-y-1.5">
                <div className="flex items-center gap-2">
                  <svg width="24" height="6">
                    <line
                      x1="0"
                      y1="3"
                      x2="24"
                      y2="3"
                      stroke="#DF6F2A"
                      strokeWidth="2"
                    />
                  </svg>
                  <span className="text-xs text-text-secondary">共享标签</span>
                </div>
                <div className="flex items-center gap-2">
                  <svg width="24" height="6">
                    <line
                      x1="0"
                      y1="3"
                      x2="24"
                      y2="3"
                      stroke="#999999"
                      strokeWidth="2"
                      strokeDasharray="4 4"
                    />
                  </svg>
                  <span className="text-xs text-text-secondary">语义相似</span>
                </div>
              </div>
            </div>
            <p className="text-xs text-text-tertiary pt-2 border-t border-border">
              点击节点查看关联详情
            </p>
          </div>
        </div>
      )}
    </div>
  )
}
