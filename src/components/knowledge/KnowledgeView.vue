<script setup lang="ts">
import { computed, ref, onMounted, nextTick } from 'vue'
import { DownOutlined } from '@ant-design/icons-vue'
import _ from "lodash"

import { useSQLStore } from '../../stores/sqlStore'
import { eventBus } from '../../utils/eventBus'
import ClauseNode from './ClauseNode.vue'

const sqlStore = useSQLStore()

// 三种模式的状态
const currentMode = ref<KnowledgeMode>('view')

// view 模式：单 annotation 选中
const viewSelectedAnnotation = ref<{ subqueryName: string; index: number } | null>(null)

// 节点展开状态管理
const expandedNodes = ref<Set<string>>(new Set())
const nodeRefs = ref<Map<string, HTMLElement>>(new Map())

// modify 模式：单节点 + 多 annotation
const modifySelectedNode = ref<string | null>(null)
const modifySelectedAnnotations = ref<string[]>([])

// delete 模式：单节点 + 多 annotation
const deleteSelectedNode = ref<string | null>(null)
const deleteSelectedAnnotations = ref<string[]>([])

// add 模式：单节点（不允许选中 annotation）
const addSelectedNode = ref<string | null>(null)
const addSelectedAnnotations = ref<string[]>([])

// 抽象当前模式的选中状态
const currentSelectedNode = computed(() => {
  switch (currentMode.value) {
    case 'modify': return modifySelectedNode.value
    case 'delete': return deleteSelectedNode.value
    case 'add': return addSelectedNode.value
    default: return null
  }
})

const currentSelectedAnnotations = computed(() => {
  switch (currentMode.value) {
    case 'modify': return modifySelectedAnnotations.value
    case 'delete': return deleteSelectedAnnotations.value
    case 'add': return addSelectedAnnotations.value
    default: return []
  }
})

// 辅助函数：获取当前模式对应的状态变量
const getCurrentModeState = () => {
  switch (currentMode.value) {
    case 'modify':
      return { selectedNode: modifySelectedNode, selectedAnnotations: modifySelectedAnnotations }
    case 'delete':
      return { selectedNode: deleteSelectedNode, selectedAnnotations: deleteSelectedAnnotations }
    case 'add':
      return { selectedNode: addSelectedNode, selectedAnnotations: addSelectedAnnotations }
    default:
      return null
  }
}

//判断是否是view界面
const isModifyLikeMode = computed(() => currentMode.value !== 'view')

const emitModeChanged = () => {
  const detail = {
    mode: currentMode.value as KnowledgeMode,
    selectedNode: currentSelectedNode.value,
    selectedAnnotations: currentSelectedAnnotations.value,
  }
  window.dispatchEvent(new CustomEvent('knowledgeModeChanged', { detail }))
}

// 处理 annotation 选中
const handleAnnotationSelect = (subqueryName: string, index: number) => {
  if (currentMode.value === 'modify' || currentMode.value === 'delete') {
    // 使用辅助函数获取当前模式的状态变量
    const state = getCurrentModeState()
    if (!state) return

    const { selectedNode, selectedAnnotations } = state
    const annotationKey = `${subqueryName}-${index}`

    // 若还未选择节点，则将节点设为该 annotation 所属 subquery
    if (!selectedNode.value) {
      selectedNode.value = subqueryName
      selectedAnnotations.value = [annotationKey]
      emitModeChanged()
      return
    }
    // 仅允许选择当前节点下的 annotations
    if (selectedNode.value !== subqueryName) {
      selectedNode.value = subqueryName
      selectedAnnotations.value = [annotationKey]
      emitModeChanged()
      return
    }

    const existingIndex = selectedAnnotations.value.findIndex(selectedKey => selectedKey === annotationKey)
    if (existingIndex !== -1) {
      selectedAnnotations.value.splice(existingIndex, 1)
    } else {
      selectedAnnotations.value.push(annotationKey)
    }
    emitModeChanged()
  } else if (currentMode.value === 'add') {
    // add 模式：不允许选中 annotation，只允许选中节点
    return
  } else {
    // view 模式：单选 annotation
    if (viewSelectedAnnotation.value?.subqueryName === subqueryName && viewSelectedAnnotation.value?.index === index) {
      viewSelectedAnnotation.value = null
      // 发送清除高亮事件
      eventBus.emit('annotation_highlight', null)
    } else {
      viewSelectedAnnotation.value = { subqueryName, index }
      // 发送高亮事件
      eventBus.emit('annotation_highlight', { subqueryName, index })
    }
  }
}

// 处理节点选中（仅 modify/delete/add 模式）
const handleNodeSelect = (nodeName: string) => {
  if (currentMode.value === 'modify' || currentMode.value === 'delete' || currentMode.value === 'add') {
    // 使用辅助函数获取当前模式的状态变量
    const state = getCurrentModeState()
    if (!state) return

    const { selectedNode, selectedAnnotations } = state

    if (selectedNode.value === nodeName) {
      // 取消选中节点
      selectedNode.value = null
      selectedAnnotations.value = []
    } else {
      // 选中新节点
      selectedNode.value = nodeName
      selectedAnnotations.value = []
    }
    emitModeChanged()
  }
}

// 处理节点展开/折叠切换
const handleToggleExpand = (nodeName: string) => {
  if (expandedNodes.value.has(nodeName)) {
    expandedNodes.value.delete(nodeName)
  } else {
    expandedNodes.value.add(nodeName)
  }
}

const switchMode = (mode: KnowledgeMode) => {
  if (currentMode.value === mode) return
  currentMode.value = mode
  emitModeChanged()
}

const onMenuClick = (info: { key: string }) => {
  switchMode(info.key as KnowledgeMode)
}

const modeButtonText = computed(() => {
  if (currentMode.value === 'view') return 'View'
  if (currentMode.value === 'modify') return 'Modify'
  if (currentMode.value === 'add') return 'Add'
  if (currentMode.value === 'delete') return 'Delete'
  return "Unsupported Mode"
})

// 清空选择并切回 view
onMounted(() => {
  window.addEventListener('exitModifyMode', () => {
    modifySelectedNode.value = null
    modifySelectedAnnotations.value = []
    deleteSelectedNode.value = null
    deleteSelectedAnnotations.value = []
    addSelectedNode.value = null
    addSelectedAnnotations.value = []
    currentMode.value = 'view'
    emitModeChanged()
  })

  // 监听节点展开事件
  eventBus.on('expand_node', (nodeName) => {
    if (typeof nodeName === 'string') {
      // 如果节点已经展开，则折叠；否则展开
      if (expandedNodes.value.has(nodeName)) {
        expandedNodes.value.delete(nodeName)
      } else {
        // 关闭其他所有节点
        expandedNodes.value.clear()
        // 展开当前节点
        expandedNodes.value.add(nodeName)

        // 滚动到节点位置
        nextTick(() => {
          const nodeElement = nodeRefs.value.get(nodeName)
          if (nodeElement) {
            nodeElement.scrollIntoView({ behavior: 'smooth', block: 'center' })
          }
        })
      }
    }
  })
})

const hasData = computed(() => {
  return (
    !!sqlStore.sqlResult && sqlStore.sqlResult.annotations.length > 0
  )
})

const structuredKnowledge = computed(() => {
  const sqlres = sqlStore.sqlResult;
  if (!sqlres) {
    return []
  }
  const sk: StructuredNode[] = [];
  const anno: SQLAnnotation[] = sqlres.annotations;
  anno.forEach((an) => {
    const found = sk.find((sk_obj) => sk_obj.name === an.subquery_name);
    if (found) {
      found.annotations.push(_.cloneDeep(an));
    } else {
      sk.push({
        name: an.subquery_name,
        sql: an.subquery_sql,
        annotations: [_.cloneDeep(an)],
      });
    }
  });
  return sk;
})
</script>

<template>
  <div class="knowledge-view">
    <div class="knowledge-header">
      <h3 class="section-title">Knowledge View</h3>
      <a-dropdown :trigger="['hover']" placement="bottomRight" class="mode-menu">
        <a-button>
          {{ modeButtonText }}
          <DownOutlined style="color: rgba(0, 0, 0, 0.25); font-size: 12px;"/>
        </a-button>
        <template #overlay>
          <a-menu @click="onMenuClick">
            <a-menu-item key="view">View</a-menu-item>
            <a-menu-item key="modify">Modify</a-menu-item>
            <a-menu-item key="add">Add</a-menu-item>
            <a-menu-item key="delete">Delete</a-menu-item>
          </a-menu>
        </template>
      </a-dropdown>
    </div>

    <!-- Default view when no data -->
    <div v-if="!hasData" class="knowledge-tree-empty">
      <!-- <img :src="knowledgeIcon" alt="Knowledge View" /> -->
    </div>

    <!-- Render structured knowledge tree -->
    <div v-else class="knowledge-tree">
      <div
        v-for="(node, index) in structuredKnowledge"
        :key="index"
        :ref="(el) => { if (el) nodeRefs.set(node.name, el as HTMLElement) }"
        class="node-container"
      >
        <ClauseNode
          :node="node"
          :selectedAnnotation="viewSelectedAnnotation"
          :isModifyMode="isModifyLikeMode"
          :isNodeSelected="currentSelectedNode === node.name"
          :selectedAnnotations="currentSelectedAnnotations"
          :isExpanded="expandedNodes.has(node.name)"
          @annotation-select="handleAnnotationSelect"
          @node-select="handleNodeSelect"
          @toggle-expand="handleToggleExpand"
        />
      </div>
    </div>
  </div>
</template>

<style scoped>
.knowledge-view {
  width: 100%;
  height: 100%;
  display: flex;
  flex-direction: column;
  overflow: hidden; /* 防止整个容器滚动 */
}

.knowledge-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 10px;
  flex-shrink: 0; /* 防止header被压缩 */
}

.section-title {
  margin: 0;
  line-height: 1;
}

:where(.css-dev-only-do-not-override-1p3hq3p).ant-btn {
  font-size: 15px;
  font-family: var(--common-font-family);
}

/* 默认视图 */
.knowledge-tree-empty {
  flex: 1;
  display: flex;
  align-items: center;
  justify-content: center;
  background-color: var(--common-background);
  color: #6c757d;
  padding: 0 16px 16px 16px;
  overflow-y: auto; /* 只有这个区域滚动 */
}

/* 知识树结构 */
.knowledge-tree {
  flex: 1;
  display: flex;
  flex-direction: column;
  gap: 12px;
  overflow-y: auto; /* 只有这个区域滚动 */
}
</style>
