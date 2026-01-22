<script setup lang="ts">
import { ref, onMounted, computed, nextTick, watchEffect, h, createApp } from 'vue'
import { useSQLStore } from '../../stores/sqlStore'
import * as d3 from 'd3'
import dagre from 'dagre'
import { getTypeIcon, getTypeColor, MAIN_QUERY } from '../../utils/utils'
import { eventBus } from '../../utils/eventBus'
import CodeEditor from './CodeEditor.vue'
import _ from 'lodash'

// 导入图标
import subqueryIcon from '@/assets/subquery.svg'
import codeIcon from '@/assets/code.svg'
import tableIcon from '@/assets/table.svg'
import numericalIcon from '@/assets/icon-numerical.svg'
import categoricalIcon from '@/assets/icon-categorical.svg'

// --- 常量定义 ---
const NODE_WIDTH = 200
const SUBQUERY_NODE_HEIGHT = 30
const KNOWLEDGE_ROW_HEIGHT = 22
const NODE_PADDING = 10
const NODE_PADDING_Y = 5
const TEXT_MAX_WIDTH = NODE_WIDTH - NODE_PADDING * 2
const FONT_SIZE = 16
const CODE_EDITOR_WIDTH = 400
const CODE_EDITOR_HEIGHT = 300
const ARROW_COLOR = "#707070";

// --- 动画配置 ---
const ANIMATION_DURATION = 500
const ANIMATION_DELAY = 50

// --- 获取store ---
const sqlStore = useSQLStore()

// --- 组件引用 ---
const svgRef = ref<SVGElement>()

// --- D3相关变量 ---
let svg: d3.Selection<SVGElement, unknown, null, undefined>
let g: d3.Selection<SVGGElement, unknown, null, undefined>
let zoom: d3.ZoomBehavior<SVGElement, unknown>

// --- 响应式数据 ---
const hasBeenRendered = ref(false)
const selectedNode = ref<string | null>(null)
const openCodeEditors = ref<Map<string, { x: number; y: number; node: FlowChartNode }>>(new Map())

// --- 用户交互状态缓存 ---
const userPositions = new Map<string, { x: number; y: number }>()
const isDragging = ref(false)

// 监听flowChartData变化，自动重新渲染
const flowChartData = computed(() => {
  const result = sqlStore.sqlResult
  if (!result?.flow_chart) return null

  // 创建数据的深拷贝，避免直接修改store数据
  const chartData = _.cloneDeep(result.flow_chart)
  return chartData
})

// 监听flowChartData变化，自动重新渲染 不能写在computed中不然会无限循环
watchEffect(() => {
  if (flowChartData.value && svg) {

    // 延迟渲染，确保DOM更新完成
    nextTick(() => {
      renderFlowChart()
    })
  }
})

// ------------------------------------------------------ 辅助函数 ------------------------------------------------------

// 计算节点高度
const getNodeHeight = (node: FlowChartNode): number => {
  if (node.type === 'knowledge') {
    console.error('Knowledge nodes not implemented.')
  } else if (node.type === 'table') {
    const columns = node.table_info?.columns?.length || 0
    if (columns === 0) {
      return SUBQUERY_NODE_HEIGHT
    }
    return SUBQUERY_NODE_HEIGHT + NODE_PADDING * 2 + columns * KNOWLEDGE_ROW_HEIGHT + 10
  } else if (node.type === 'subquery') {
    const columns = node.table_info?.columns?.length || 0
    const annotations = node.annotations?.length || 0
    let totalHeight = SUBQUERY_NODE_HEIGHT
    
    // 如果有列信息，添加列信息的高度
    if (columns > 0) {
      totalHeight += NODE_PADDING * 2 + columns * KNOWLEDGE_ROW_HEIGHT + 10
    }
    
    // 如果有annotations，添加annotations的高度
    if (annotations > 0) {
      totalHeight += NODE_PADDING * 2 + annotations * KNOWLEDGE_ROW_HEIGHT
    }
    
    return totalHeight
  }
  return SUBQUERY_NODE_HEIGHT
}

// 文本截断
const truncateText = (text: string, maxWidth: number): string => {
  const avgCharWidth = FONT_SIZE * 0.6
  const maxChars = Math.floor(maxWidth / avgCharWidth)
  if (text.length > maxChars) {
    return text.substring(0, maxChars) + '...'
  }
  return text
}

// 创建箭头标记
const createArrowMarker = () => {
  svg.selectAll('defs').remove()
  svg.append('defs').append('marker')
    .attr('id', 'arrowhead')
    .attr('viewBox', '0 -5 10 10')
    .attr('refX', 9)
    .attr('refY', 0)
    .attr('orient', 'auto')
    .attr('markerWidth', 6)
    .attr('markerHeight', 6)
    .append('path')
    .attr('d', 'M0,-5L10,0L0,5')
    .attr('fill', ARROW_COLOR)
}

// 根据边的类型生成路径
const getEdgePath = (fromNode: FlowChartNode, toNode: FlowChartNode, edgeType: string) => {
  const fromHeight = getNodeHeight(fromNode)
  let startX: number, startY: number

  // 根据节点类型确定连线的起始位置 - 改为右侧中间
  if (fromNode.type === 'table') {
    // table节点从右侧中间连线
    startX = fromNode.x! + NODE_WIDTH
    startY = fromNode.y! + fromHeight / 2
  } else {
    // 其他节点从右侧中间连线
    startX = fromNode.x! + NODE_WIDTH
    startY = fromNode.y! + fromHeight / 2
  }

  const endX = toNode.x! // 终点改为左侧中间
  const endY = toNode.y! + getNodeHeight(toNode) / 2

  if (edgeType === 'arrow' || edgeType === 'line') {
    // 直线连接
    return `M ${startX} ${startY} L ${endX} ${endY}`
  } else {
    // 曲线连接 - 使用贝塞尔曲线
    const controlPoint1X = startX + (endX - startX) * 0.3
    const controlPoint1Y = startY
    const controlPoint2X = endX - (endX - startX) * 0.3
    const controlPoint2Y = endY

    return `M ${startX} ${startY} C ${controlPoint1X} ${controlPoint1Y}, ${controlPoint2X} ${controlPoint2Y}, ${endX} ${endY}`
  }
}

// ------------------------------------------------------ 辅助函数结束 ------------------------------------------------------

// 渲染代码编辑器
const renderCodeEditors = () => {
  // 清除现有的编辑器
  g.selectAll('.code-editor-group').remove()

  // 渲染每个打开的编辑器
  openCodeEditors.value.forEach((editorInfo) => {
    const editorGroup = g.append('g')
      .attr('class', 'code-editor-group')
      .attr('transform', `translate(${editorInfo.x}, ${editorInfo.y})`)
      .datum({ nodeName: editorInfo.node.name })

    // 创建编辑器背景
    editorGroup.append('rect')
      .attr('width', CODE_EDITOR_WIDTH)
      .attr('height', CODE_EDITOR_HEIGHT)
      .attr('fill', 'white')

    // 创建编辑器头部
    const headerGroup = editorGroup.append('g')
      .attr('transform', 'translate(0, 0)')

    // 添加subquery图标
    headerGroup.append('image')
      .attr('href', subqueryIcon)
      .attr('width', 16)
      .attr('height', 16)
      .attr('x', 10)
      .attr('y', 12)

    // 添加名称文本
    const text = headerGroup.append('text')
      .attr('x', 35)
      .attr('y', 25)
      .attr('font-size', `${FONT_SIZE}px`)
      .attr('font-weight', 'bold')
      .attr('font-family', 'var(--common-font-family)')
      .text(truncateText(editorInfo.node.name, CODE_EDITOR_WIDTH - 70))

    text.append('title').text(editorInfo.node.name)

    // 使用foreignObject来嵌入Vue组件
    const codeForeignObject = editorGroup.append('foreignObject')
      .attr('width', CODE_EDITOR_WIDTH - 20)
      .attr('height', CODE_EDITOR_HEIGHT - 50)
      .attr('x', 10)
      .attr('y', 40)

    // 创建div容器
    const div = document.createElement('div')
    div.style.width = '100%'
    div.style.height = '100%'
    div.style.background = 'white'
    div.style.borderRadius = '4px'
    div.style.overflow = 'hidden'

    // 创建Vue组件实例
    const codeEditor = h(CodeEditor, {
      sql: editorInfo.node.sql || '',
      annotations: editorInfo.node.annotations || [],
      type: 'subquery',
      subqueryName: editorInfo.node.name
    })

    // 将组件挂载到div上
    const app = createApp({ render: () => codeEditor })
    app.mount(div)

    // 将div添加到foreignObject
    codeForeignObject.node()?.appendChild(div)
  })
}

// 渲染子查询节点
const renderSubqueryNode = (nodeGroup: d3.Selection<SVGGElement, FlowChartNode, SVGGElement, unknown>) => {
  const nodeName = nodeGroup.datum().name
  const nodeHeight = getNodeHeight(nodeGroup.datum())

  // 创建外层矩形
  nodeGroup.append('rect')
    .attr('width', NODE_WIDTH)
    .attr('height', nodeHeight)
    .attr('fill', 'white')
    .attr('stroke', 'none')
    .attr('filter', () => selectedNode.value === nodeName ? 'drop-shadow(0 0 8px #1890ff)' : 'none')

  // 渲染表头部分
  const headerGroup = nodeGroup.append('g')
    .attr('transform', `translate(0, 0)`)

  // 添加subquery图标
  headerGroup.append('image')
    .attr('href', subqueryIcon)
    .attr('width', 16)
    .attr('height', 16)
    .attr('x', 10)
    .attr('y', 12)

  // 添加名称文本
  const text = headerGroup.append('text')
    .attr('x', 35)
    .attr('y', 25)
    .attr('font-size', `${FONT_SIZE}px`)
    .attr('font-weight', 'bold')
    .attr('font-family', 'var(--common-font-family)')
    .text((d) => truncateText(d.name, NODE_WIDTH - 70))

  text.append('title').text((d) => d.name)

  // 添加code图标
  headerGroup.append('image')
    .attr('class', 'code-icon')
    .attr('href', codeIcon)
    .attr('width', 16)
    .attr('height', 16)
    .attr('x', NODE_WIDTH - 26)
    .attr('y', 12)

  // 渲染列信息部分
  const columnsGroup = nodeGroup.append('g')
    .attr('transform', `translate(${NODE_PADDING}, ${SUBQUERY_NODE_HEIGHT + 5})`)

  const columns = nodeGroup.datum().table_info?.columns || []
  if (columns.length > 0) {
    const boxHeight = columns.length * KNOWLEDGE_ROW_HEIGHT + 10
    columnsGroup.append('rect')
      .attr('x', 0)
      .attr('y', 0)
      .attr('width', TEXT_MAX_WIDTH)
      .attr('height', boxHeight)
      .attr('fill', 'none')
      .attr('stroke', 'var(--common-border-bg)')
      .attr('stroke-width', 2)
      .attr('rx', 6)
      .attr('ry', 6)

    columnsGroup.selectAll('.column-row')
      .data(columns)
      .join('g')
      .attr('class', 'column-row')
      .attr('transform', (d, i) => `translate(0, ${i * KNOWLEDGE_ROW_HEIGHT + 5})`)
      .each(function(d: string, i: number) {
        const row = d3.select(this)
        const nodeData = nodeGroup.datum()
        const columnType = nodeData.table_info?.column_types?.[i] || 'unknown'

        // 添加数据类型图标
        const iconPath = columnType === 'numerical' ? numericalIcon : categoricalIcon
        row.append('image')
          .attr('href', iconPath)
          .attr('width', 16)
          .attr('height', 16)
          .attr('x', 5)
          .attr('y', 2)

        // 添加列名文本
        const text = row.append('text')
          .attr('x', 25)
          .attr('y', 14)
          .attr('font-size', `${FONT_SIZE}px`)
          .attr('font-weight', 'normal')
          .attr('font-family', 'var(--common-font-family)')
          .attr('fill', '#666')
          .text(truncateText(d, TEXT_MAX_WIDTH - 30))

        text.append('title').text(d)
      })
  }

  // 渲染annotations部分
  const annotations = nodeGroup.datum().annotations || []
  if (annotations.length > 0) {
    // 计算annotations的起始Y位置
    let annotationsStartY = SUBQUERY_NODE_HEIGHT + 5
    if (columns.length > 0) {
      annotationsStartY += NODE_PADDING * 2 + columns.length * KNOWLEDGE_ROW_HEIGHT
    }

    const annotationsGroup = nodeGroup.append('g')
      .attr('transform', `translate(${NODE_PADDING}, ${annotationsStartY})`)

    // 创建annotations的边框
    const boxHeight = annotations.length * KNOWLEDGE_ROW_HEIGHT + 10
    annotationsGroup.append('rect')
      .attr('x', 0)
      .attr('y', 0)
      .attr('width', TEXT_MAX_WIDTH)
      .attr('height', boxHeight)
      .attr('fill', 'none')

    // 渲染每个annotation
    annotationsGroup.selectAll('.annotation-row')
      .data(annotations)
      .join('g')
      .attr('class', 'annotation-row')
      .attr('transform', (d, i) => `translate(0, ${i * KNOWLEDGE_ROW_HEIGHT + 5})`)
      .each(function(d) {
        const row = d3.select(this)

        // 添加背景矩形
        const bgWidth = TEXT_MAX_WIDTH
        row.append('rect')
          .attr('x', 0)
          .attr('y', 0)
          .attr('width', bgWidth)
          .attr('height', 20)
          .attr('fill', getTypeColor(d.concept.type))

        // 添加图标
        row.append('image')
          .attr('href', getTypeIcon(d.concept.type))
          .attr('width', 16)
          .attr('height', 16)
          .attr('x', 5)
          .attr('y', 2)

        // 添加文本
        const text = row.append('text')
          .attr('x', 25)
          .attr('y', 14)
          .attr('font-size', `${FONT_SIZE}px`)
          .attr('font-weight', 'bold')
          .attr('font-family', 'var(--common-font-family)')
          .text(truncateText(d.concept.name, bgWidth - 30))

        text.append('title').text(d.concept.name)
      })
  }
}

// 渲染表节点
const renderTableNode = (nodeGroup: d3.Selection<SVGGElement, FlowChartNode, SVGGElement, unknown>) => {
  const nodeHeight = getNodeHeight(nodeGroup.datum())
  const nodeName = nodeGroup.datum().name

  // 创建外层白色矩形
  nodeGroup.append('rect')
    .attr('width', NODE_WIDTH)
    .attr('height', nodeHeight)
    .attr('fill', 'white')
    .attr('stroke', 'none')
    .attr('filter', () => selectedNode.value === nodeName ? 'drop-shadow(0 0 8px #1890ff)' : 'none')

  // 渲染表头部分（类似subquery）
  const headerGroup = nodeGroup.append('g')
    .attr('transform', `translate(0, 0)`)

  // 添加subquery图标
  headerGroup.append('image')
    .attr('href', tableIcon)
    .attr('width', 16)
    .attr('height', 16)
    .attr('x', 10)
    .attr('y', 12)

  // 添加表名文本
  const text = headerGroup.append('text')
    .attr('x', 35)
    .attr('y', 25)
    .attr('font-size', `${FONT_SIZE}px`)
    .attr('font-weight', 'bold')
    .attr('font-family', 'var(--common-font-family)')
    .text((d) => truncateText(d.name, NODE_WIDTH - 70))

  text.append('title').text((d) => d.name)

  // 渲染列信息部分 - 使用一个带边框的块
  const columnsGroup = nodeGroup.append('g')
    .attr('transform', `translate(${NODE_PADDING}, ${SUBQUERY_NODE_HEIGHT + 5})`)

  // 创建外层带边框的块（无底色）
  const columns = nodeGroup.datum().table_info?.columns || []
  if (columns.length > 0) {
    const boxHeight = columns.length * KNOWLEDGE_ROW_HEIGHT + 10
    columnsGroup.append('rect')
      .attr('x', 0)
      .attr('y', 0)
      .attr('width', TEXT_MAX_WIDTH)
      .attr('height', boxHeight)
      .attr('fill', 'none')
      .attr('stroke', 'var(--common-border-bg)')
      .attr('stroke-width', 2)
      .attr('rx', 6)
      .attr('ry', 6)

    // 在框内添加列名和数据类型图标
    columnsGroup.selectAll('.column-row')
      .data(columns)
      .join('g')
      .attr('class', 'column-row')
      .attr('transform', (d, i) => `translate(0, ${i * KNOWLEDGE_ROW_HEIGHT + 5})`)
      .each(function(d, i) {
        const row = d3.select(this)
        const nodeData = nodeGroup.datum()
        const columnType = nodeData.table_info?.column_types?.[i] || 'unknown'

        // 添加数据类型图标
        const iconPath = columnType === 'numerical' ? numericalIcon : categoricalIcon
        row.append('image')
          .attr('href', iconPath)
          .attr('width', 16)
          .attr('height', 16)
          .attr('x', 5)
          .attr('y', 2)

        // 添加列名文本
        const text = row.append('text')
          .attr('x', 25)
          .attr('y', 14)
          .attr('font-size', `${FONT_SIZE}px`)
          .attr('font-weight', 'normal')
          .attr('font-family', 'var(--common-font-family)')
          .attr('fill', '#666')
          .text(truncateText(d, TEXT_MAX_WIDTH - 30))

        text.append('title').text(d)
      })
  }
}

// 渲染节点 - 使用 D3 transition 实现平滑动画
const renderNodes = () => {
  if (!flowChartData.value) return

  const nodeSelection = g.selectAll<SVGGElement, FlowChartNode>('.node')
    .data(flowChartData.value.nodes, (d: FlowChartNode) => d.name)

  // 处理新增节点
  const enterNodes = nodeSelection.enter().append('g')
    .attr('class', 'node')
    .attr('transform', 'translate(0, 0)')
    .style('cursor', 'pointer')

  enterNodes.append('title').text((d: FlowChartNode) => d.name)

  // 渲染新增节点内容
  enterNodes.each(function(d: FlowChartNode) {
    const nodeElement = d3.select(this) as unknown as d3.Selection<SVGGElement, FlowChartNode, SVGGElement, unknown>
    if (d.type === 'knowledge') {
      // renderKnowledgeNode(nodeElement)
      console.error('Knowledge nodes not implemented.')
    } else if (d.type === 'subquery') {
      renderSubqueryNode(nodeElement)
    } else if (d.type === 'table') {
      renderTableNode(nodeElement)
    }
  })

  // 添加点击事件
  enterNodes.on('click', (event, d: FlowChartNode) => {
    handleNodeClick(d)
  })

  // 添加拖拽事件
  enterNodes.call(d3.drag<SVGGElement, FlowChartNode>()
    .on('start', function(event, d) {
      handleNodeClick(d)
      isDragging.value = true
      d3.select(this).raise()
    })
    .on('drag', function(event, d) {
      d.x = event.x
      d.y = event.y
      d3.select(this).attr('transform', `translate(${d.x}, ${d.y})`)

      // 实时更新相关边的位置
      updateConnectedEdges(d.name)

      // 更新代码编辑器位置
      updateCodeEditorPositions(d.name)
    })
    .on('end', function(event, d) {
      isDragging.value = false
      // 保存用户位置
      userPositions.set(d.name, { x: d.x!, y: d.y! })
      // 确保边的位置最终更新
      updateConnectedEdges(d.name)
      // 确保代码编辑器位置最终更新
      updateCodeEditorPositions(d.name)
    })
  )

  // 新增节点动画到目标位置
  enterNodes.transition()
    .duration(ANIMATION_DURATION)
    .delay((d, i) => i * ANIMATION_DELAY)
    .attr('transform', (d: FlowChartNode) => `translate(${d.x}, ${d.y})`)

  // 处理更新节点
  const updateNodes = nodeSelection.transition()
    .duration(ANIMATION_DURATION)
    .attr('transform', (d: FlowChartNode) => `translate(${d.x}, ${d.y})`)

  // 重新渲染节点内容以更新选中状态
  updateNodes.each(function(d: FlowChartNode) {
    const nodeElement = d3.select(this) as unknown as d3.Selection<SVGGElement, FlowChartNode, SVGGElement, unknown>
    // 清除现有内容
    nodeElement.selectAll('*').remove()
    // 重新渲染
    if (d.type === 'knowledge') {
      console.error('Knowledge nodes not implemented.')
    } else if (d.type === 'subquery') {
      renderSubqueryNode(nodeElement)
    } else if (d.type === 'table') {
      renderTableNode(nodeElement)
    }
  })

  // 处理删除节点
  nodeSelection.exit().transition()
    .duration(ANIMATION_DURATION / 2)
    .remove()
}

// 渲染边 - 使用 D3 transition 实现平滑动画
const renderEdges = () => {
  if (!flowChartData.value) return

  // 创建箭头标记
  createArrowMarker()

  const edgeSelection = g.selectAll<SVGPathElement, FlowChartEdge>('.edge')
    .data(flowChartData.value.edges, (d: FlowChartEdge) => `${d.from}-${d.to}`)

  // 处理新增边
  const enterEdges = edgeSelection.enter().append('path')
    .attr('class', 'edge')
    .attr('stroke', ARROW_COLOR)
    .attr('stroke-width', 2)
    .attr('fill', 'none')
    .attr('marker-end', (d: FlowChartEdge) => d.type === 'arrow' ? 'url(#arrowhead)' : null)
    .attr('d', (d: FlowChartEdge) => {
      const fromNode = flowChartData.value!.nodes.find((n: FlowChartNode) => n.name === d.from)
      if (fromNode && fromNode.x !== undefined && fromNode.y !== undefined) {
        const fromHeight = getNodeHeight(fromNode)
        return `M ${fromNode.x + NODE_WIDTH / 2} ${fromNode.y + fromHeight} L ${fromNode.x + NODE_WIDTH / 2} ${fromNode.y + fromHeight}`
      }
      return ''
    })

  // 新增边动画到完整路径
  enterEdges.transition()
    .duration(ANIMATION_DURATION)
    .delay((d, i) => i * ANIMATION_DELAY)
    .attr('d', (d: FlowChartEdge) => {
      const fromNode = flowChartData.value!.nodes.find((n: FlowChartNode) => n.name === d.from)
      const toNode = flowChartData.value!.nodes.find((n: FlowChartNode) => n.name === d.to)
      if (fromNode && toNode && fromNode.x !== undefined && fromNode.y !== undefined && toNode.x !== undefined && toNode.y !== undefined) {
        return getEdgePath(fromNode, toNode, d.type)
      }
      return ''
    })

  // 处理更新边
  edgeSelection.transition()
    .duration(ANIMATION_DURATION)
    .attr('d', (d: FlowChartEdge) => {
      const fromNode = flowChartData.value!.nodes.find((n: FlowChartNode) => n.name === d.from)
      const toNode = flowChartData.value!.nodes.find((n: FlowChartNode) => n.name === d.to)
      if (fromNode && toNode && fromNode.x !== undefined && fromNode.y !== undefined && toNode.x !== undefined && toNode.y !== undefined) {
        return getEdgePath(fromNode, toNode, d.type)
      }
      return ''
    })

  // 处理删除边
  edgeSelection.exit().transition()
    .duration(ANIMATION_DURATION / 2)
    .remove()
}

// 更新连接的边
const updateConnectedEdges = (nodeName: string) => {
  if (!flowChartData.value) return

  g.selectAll<SVGPathElement, FlowChartEdge>('.edge').each(function(this: SVGPathElement, d: FlowChartEdge) {
    if (d.from === nodeName || d.to === nodeName) {
      const fromNode = flowChartData.value!.nodes.find((n: FlowChartNode) => n.name === d.from)
      const toNode = flowChartData.value!.nodes.find((n: FlowChartNode) => n.name === d.to)
      if (fromNode && toNode && fromNode.x !== undefined && fromNode.y !== undefined && toNode.x !== undefined && toNode.y !== undefined) {
        const path = getEdgePath(fromNode, toNode, d.type)
        d3.select(this).attr('d', path)
      }
    }
  })
}

// 更新代码编辑器位置
const updateCodeEditorPositions = (nodeName: string) => {
  if (!openCodeEditors.value.has(nodeName)) return

  const editorInfo = openCodeEditors.value.get(nodeName)!
  const node = flowChartData.value!.nodes.find((n: FlowChartNode) => n.name === nodeName)

  if (node && node.x !== undefined && node.y !== undefined) {
    editorInfo.x = node.x + NODE_WIDTH + 20
    editorInfo.y = node.y

    // 更新编辑器组的位置
    g.selectAll('.code-editor-group').each(function(d: unknown) {
      const element = this as SVGElement
      if (d && typeof d === 'object' && 'nodeName' in d && d.nodeName === nodeName) {
        d3.select(element).attr('transform', `translate(${editorInfo.x}, ${editorInfo.y})`)
      }
    })
  }
}

// --- 初始化SVG和缩放 ---
const initSVG = () => {
  if (!svgRef.value) return

  svg = d3.select(svgRef.value)
  g = svg.append('g')

  // 设置缩放行为
  zoom = d3.zoom<SVGElement, unknown>()
    .scaleExtent([0.1, 4])
    .on('zoom', (event) => {
      g.attr('transform', event.transform)
    })

  svg.call(zoom)

  // 添加SVG点击事件，用于关闭所有代码编辑器
  svg.on('click', (event) => {
    // 检查点击的是否是空白区域（不是节点或代码编辑器）
    const target = event.target as Element
    if (target === svg.node() || (target.tagName === 'g' && !target.classList.contains('node') && !target.classList.contains('code-editor-group'))) {
      // 关闭所有代码编辑器
      openCodeEditors.value.clear()
      renderCodeEditors()
    }
  })
}

// 应用dagre布局
const applyLayout = () => {
  if (!flowChartData.value) return

  const graph = new dagre.graphlib.Graph()
  graph.setDefaultEdgeLabel(() => ({}))
  graph.setGraph({
    rankdir: 'LR', // 改为左右布局
    nodesep: 60,
    edgesep: 30,
    ranksep: 80
  })

  // 添加节点
  flowChartData.value.nodes.forEach((node: FlowChartNode) => {
    const height = getNodeHeight(node)
    graph.setNode(node.name, { width: NODE_WIDTH, height })
  })

  // 添加边
  flowChartData.value.edges.forEach((edge: FlowChartEdge) => {
    graph.setEdge(edge.from, edge.to)
  })

  // 计算布局
  dagre.layout(graph)

  // 更新节点位置
  flowChartData.value.nodes.forEach((node: FlowChartNode) => {
    const nodeData = graph.node(node.name)
    if (nodeData) {
      node.x = nodeData.x - nodeData.width / 2
      node.y = nodeData.y - nodeData.height / 2
    }
  })
}

const isAllTableInfoLoaded = (nodes: FlowChartNode[]): boolean => {
  let has_loaded: boolean = true;
  for (let i = 0; i < nodes.length; i++) {
    const node = nodes[i];
    if (node.type === "subquery" && !node.table_info) {
      has_loaded = false;
      break;
    }
  }
  return has_loaded;
}

// 渲染流程图
const renderFlowChart = () => {
  if (!flowChartData.value || !svg) return

  // 应用布局
  applyLayout()

  // 渲染节点和边
  renderEdges()
  renderNodes()

  // 渲染代码编辑器
  renderCodeEditors()

  // 确保初始视图居中
  if (!hasBeenRendered.value) {
    centerView()
    hasBeenRendered.value = true
  }

  // 确保所有的table_info都不为undefined. 如有undefined则不自动选中
  if (isAllTableInfoLoaded(flowChartData.value.nodes)) {
    // 自动选中 "MAIN_QUERY" 节点
    const mainQueryNode = flowChartData.value.nodes.find(node => node.name === MAIN_QUERY)
    if (mainQueryNode && selectedNode.value !== mainQueryNode.name) {
      // 延迟执行，等待动画完成后再自动选中
      setTimeout(() => {
        handleNodeClick(mainQueryNode)
        centerView()
      }, ANIMATION_DURATION + flowChartData.value.nodes.length * ANIMATION_DELAY + 100) // 等待所有动画完成
    }
  }
}

// 确保初始视图居中
const centerView = () => {
  if (!g.node() || !svgRef.value) return

  const graphWidth = g.node()?.getBBox().width || 0
  const graphHeight = g.node()?.getBBox().height || 0
  const svgWidth = svgRef.value?.clientWidth || 0
  const svgHeight = svgRef.value?.clientHeight || 0

  if (graphWidth > 0 && svgWidth > 0) {
    const scale = Math.min(1, Math.min(svgWidth / graphWidth, svgHeight / graphHeight) * 0.9)
    const translateX = (svgWidth - graphWidth * scale) / 2
    const translateY = 50

    // 使用平滑动画过渡到目标位置
    const targetTransform = d3.zoomIdentity.translate(translateX, translateY).scale(scale)

    svg.transition()
      .duration(ANIMATION_DURATION)
      .ease(d3.easeCubicOut)
      .call(zoom.transform, targetTransform)
  }
}

// 处理节点点击
const handleNodeClick = (node: FlowChartNode) => {
  // 更新选中状态
  selectedNode.value = selectedNode.value === node.name ? null : node.name

  // 如果节点有table_info且有samples数据，发送到DataView
  if (node.table_info && node.table_info.samples && node.table_info.samples.length > 0) {
    eventBus.emit('table_data', node.table_info)
  }

  // 发送展开节点事件到KnowledgeView
  eventBus.emit('expand_node', node.name)

  // 统一处理代码编辑器逻辑
  if (node.type === 'subquery' && selectedNode.value === node.name) {
    // 只有subquery类型节点被选中时才展开代码编辑器
    openCodeEditors.value.clear()
    openCodeEditors.value.set(node.name, {
      x: node.x! + NODE_WIDTH + 20,
      y: node.y!,
      node
    })
  } else {
    // 其他情况都关闭所有代码编辑器
    openCodeEditors.value.clear()
  }
  
  // 重新渲染以更新编辑器位置
  renderCodeEditors()

  // 重新渲染以更新视觉效果
  renderNodes()
}

// 重置布局和视图
const resetLayout = () => {
  hasBeenRendered.value = false
  selectedNode.value = null
  userPositions.clear()
  openCodeEditors.value.clear()
  if (flowChartData.value) {
    renderFlowChart()
  }
}

// 暴露方法给父组件
defineExpose({
  resetLayout
})

// 组件挂载后初始化
onMounted(() => {
  initSVG()
  // 使用nextTick确保computed已经计算完成
  nextTick(() => {
    if (flowChartData.value) {
      renderFlowChart()
    }
  })
})
</script>

<template>
  <svg ref="svgRef" class="flow-chart-svg" width="100%" height="100%">
  </svg>
</template>

<style scoped>
.flow-chart-svg {
  background-color: #f6f6f8;
  cursor: grab;
}

</style>
