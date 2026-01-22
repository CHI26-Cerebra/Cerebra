<script setup lang="ts">
import { type PropType, computed } from 'vue'
import descriptionIcon from '@/assets/description.svg'
import numberIcon from '@/assets/number.svg'
import { eventBus } from '../../utils/eventBus'
import {
  typeIcons,
  highlightColors,
  getTypeIcon as getIconByType,
  getTypeColor as getColorByType,
  getAnnotationTableData,
  getDisplayedClause
} from '../../utils/utils'

// Define the recursive component.
defineOptions({
  name: 'ClauseNode'
})

const props = defineProps({
  node: {
    type: Object as PropType<StructuredNode>,
    required: true
  },
  selectedAnnotation: {
    type: Object as PropType<{ subqueryName: string; index: number } | null>,
    default: null
  },
  isModifyMode: {
    type: Boolean,
    default: false
  },
  isNodeSelected: {
    type: Boolean,
    default: false
  },
  selectedAnnotations: {
    type: Array as PropType<string[]>,
    default: () => []
  },
  isExpanded: {
    type: Boolean,
    default: false
  }
})

const emit = defineEmits<{
  'annotation-select': [subqueryName: string, index: number]
  'node-select': [nodeName: string]
  'toggle-expand': [nodeName: string]
}>()

// State for each node - 使用外部传入的展开状态
const isClauseExpanded = computed(() => props.isExpanded)

// 计算当前 clause 是否被选中
const isClauseSelected = computed(() => {
  if (props.isModifyMode) {
    return props.isNodeSelected
  } else {
    // 普通模式： 不允许选中
    return false
  }
})

// 计算当前 annotation 是否被选中
const isAnnotationSelected = computed(() => (index: number) => {
  if (props.isModifyMode) {
    // 修改模式：检查是否在selectedAnnotations数组中，使用唯一标识符
    const annotationKey = `${props.node.name}-${index}`
    return props.selectedAnnotations.includes(annotationKey)
  } else {
    // 普通模式：检查是否与selectedAnnotation匹配
    return props.selectedAnnotation?.subqueryName === props.node.name &&
           props.selectedAnnotation?.index === index
  }
})

// Toggle selection for an annotation
const toggleSelect = (index: number) => {
  emit('annotation-select', props.node.name, index)
}


// Helper functions to get annotation details
const getTitle = (annotation: SQLAnnotation) => {
  return annotation.concept.name
}

const getDescription = (annotation: SQLAnnotation) => {
  return annotation.concept.description
}

const getTypeColor = (annotation: SQLAnnotation) => {
  const type = annotation.concept.type
  return getColorByType(type)
}

const getTypeIcon = (annotation: SQLAnnotation) => {
  const type = annotation.concept.type
  return getIconByType(type)
}

// Helper functions for annotation badge
const getAnnotationType = (annotation: SQLAnnotation) => {
  return annotation.concept.type
}

const getBadgeType = (annotation: SQLAnnotation) => {
  return getAnnotationType(annotation)
}

const getBadgeColor = (annotation: SQLAnnotation) => {
  const type = getBadgeType(annotation)
  return highlightColors[type as keyof typeof highlightColors] || highlightColors.default
}

const getBadgeIcon = (annotation: SQLAnnotation) => {
  const type = getBadgeType(annotation)
  return typeIcons[type as keyof typeof typeIcons] || typeIcons.default
}

// 格式化中间结果显示文本
const formatIntermediateResult = (result: IntermediateQueryRes, annotation: SQLAnnotation): string => {
  if (!result) return ''

  switch (result.query_type) {
    case 'relation':
      if (result.relation_res) {
        const { num_rows, dst_table_col } = result.relation_res
        const num_cols = dst_table_col.length
        return `Find <strong>${num_rows}</strong> rows x <strong>${num_cols}</strong> columns`
      }
      break

    case 'calculation':
      if (result.calculation_res) {
        const { dst_table_col, dst_table_samp } = result.calculation_res
        if (dst_table_col.length > 0 && dst_table_samp.length > 0) {
          const columnName = dst_table_col[0]
          const sampleValues = dst_table_samp.join(', ')
          return `${columnName}: <strong>${sampleValues}</strong>`
        }
      }
      break

    case 'condition':
      if (result.condition_res) {
        const { num_rows_no_cond, num_rows_one_cond, num_rows_all_cond } = result.condition_res
        return `<strong>${num_rows_no_cond}</strong> → <strong>${num_rows_one_cond}</strong> records (Full condition: <strong>${num_rows_no_cond}</strong> → <strong>${num_rows_all_cond}</strong> records)`
      }
      break

    case 'dimension':
      if (result.dimension_res) {
        const { dst_table_col, dst_table_samp } = result.dimension_res
        if (dst_table_col.length > 0 && dst_table_samp.length > 0) {
          const columnName = dst_table_col[0]
          const distinctValues = dst_table_samp.join(', ')
          return `${columnName}: <strong>${distinctValues}</strong>`
        }
      }
      break

    case 'output':
      if (result.output_res) {
        const { num_rows, num_rows_wo, dst_table_samp, dst_table_samp_wo } = result.output_res

        const formatData = (data: (string | number | null)[][], maxItems: number, recordCount: number) => {
          if (!data || data.length === 0) {
            return `[<strong>${recordCount}</strong> records]`
          }

          const items = data.slice(0, maxItems)
          const formattedItems = items.map(item => {
            if (Array.isArray(item)) {
              const values = item.map(val => val !== null ? val : 'null').join(', ')
              return `<strong>(${values})</strong>`
            }
            return `<strong>(${item})</strong>`
          }).join(', ')

          const suffix = data.length > maxItems ? '...' : ''
          return `${formattedItems}${suffix} [<strong>${recordCount}</strong> records]`
        }

        // 检查是否是合并后的order+limit（通过名称包含"+"来判断）
        const isMergedOrderLimit = annotation.concept.name.includes(' + ') && 
                                   annotation.concept.name.toLowerCase().includes('order') && 
                                   annotation.concept.name.toLowerCase().includes('limit')

        if (isMergedOrderLimit) {
          // 对于合并的order+limit，显示三个部分：order前 → order后 → limit截取后的结果
          const beforeData = formatData(dst_table_samp_wo, 3, num_rows_wo)
          const orderData = formatData(dst_table_samp, 3, num_rows)
          
          // 第三部分：从order结果中截取limit_rows行数的数据
          const limitRows = annotation.limit_rows || 0
          const limitedData = dst_table_samp.slice(0, limitRows)
          const limitDisplayData = formatData(limitedData, 7, limitRows)
          
          return `${beforeData} → ${orderData} → ${limitDisplayData}`
        } else {
          // 普通的output显示
          const beforeData = formatData(dst_table_samp_wo, 7, num_rows_wo)
          const afterData = formatData(dst_table_samp, 7, num_rows)
          return `${beforeData} → ${afterData}`
        }
      }
      break
  }

  return ''
}

// 处理annotation点击，显示对应的表格数据
const handleAnnotationClick = (annotation: SQLAnnotation) => {
  // 获取annotation对应的表格数据
  const tableData = getAnnotationTableData(annotation as unknown as SQLAnnotation)
  if (tableData) {
    // 通过事件总线发送表格数据到DataView
    eventBus.emit('table_data', tableData)
  }
}

// 检查是否正在加载 - 直接从 props 中检查
const isLoadingResult = (annotation: SQLAnnotation) => {
  return !annotation.intermediate_result
}

const handleClauseBarClick = () => {
  if (props.isModifyMode) {
    emit('node-select', props.node.name)
  } else {
    // 非修改模式下，手动切换展开状态
    emit('toggle-expand', props.node.name)
  }
}
</script>

<template>
  <div class="clause-node">
    <!-- Clause Bar -->
    <div
      class="clause-bar"
      :class="{
        'selected': isClauseSelected,
        'modify-mode': isModifyMode
      }"
      @click="handleClauseBarClick"
    >
      <div class="clause-name-box">
        <span class="clause-name">{{ node.name }}</span>
      </div>
      <div class="clause-annotation-badges">
        <div
          v-for="(annotation, index) in node.annotations"
          :key="index"
          class="annotation-badge"
          :style="{ backgroundColor: getBadgeColor(annotation) }"
        >
          <img :src="getBadgeIcon(annotation)" class="type-icon" alt="Type Icon" />
        </div>
      </div>
    </div>

    <!-- Content (Annotations) -->
    <transition name="expand-collapse">
      <div v-if="isClauseExpanded" class="clause-content">
        <!-- Annotations -->
        <div v-if="node.annotations && node.annotations.length > 0" class="node-annotations">
          <div
            v-for="(annotation, index) in node.annotations"
            :key="index"
            class="annotation-item"
          >
            <div
              class="annotation-card"
              :class="{ selected: isAnnotationSelected(index) }"
              @click="toggleSelect(index)"
            >
            <div class="annotation-content" @click="handleAnnotationClick(annotation)">
                <div class="card-header">
                  <div class="title-section">
                    <div class="title">{{ getDisplayedClause(annotation.clause) }}</div>
                    <div class="type-badge" :style="{ backgroundColor: getTypeColor(annotation) }">
                      <img :src="getTypeIcon(annotation)" class="type-icon" alt="Type Icon" />
                      <span class="type-text">{{
                        getTitle(annotation)
                      }}</span>
                    </div>
                  </div>
                  <!-- <div class="actions">
                    <img :src="plusIcon" class="action-icon" alt="Add" @click.stop />
                    <img :src="wrenchIcon" class="action-icon" alt="Settings" @click.stop />
                    <img :src="searchIcon" class="action-icon" alt="Search" @click.stop />
                  </div> -->
                </div>
                <div class="description-section">
                  <div class="description-row">
                    <img :src="descriptionIcon" class="row-icon" alt="Description" />
                    <span class="description-text" :title="getDescription(annotation)">{{ getDescription(annotation) }}</span>
                  </div>
                  <div class="intermediate-result-row" v-if="annotation.intermediate_result">
                    <img :src="numberIcon" class="row-icon" alt="Number" />
                    <span class="intermediate-result-text">
                      <span v-html="formatIntermediateResult(annotation.intermediate_result, annotation)"></span>
                    </span>
                  </div>
                  <div class="intermediate-result-row" v-else-if="isLoadingResult(annotation)">
                    <img :src="numberIcon" class="row-icon" alt="Number" />
                    <span class="intermediate-result-text loading">Loading...</span>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>
    </transition>
  </div>
</template>

<style scoped>
.clause-node {
  width: 100%;
  background-color: #ffffff;
  margin-bottom: 8px;
}

.clause-bar {
  background-color: var(--common-background);
  padding: 6px 12px;
  cursor: pointer;
  display: flex;
  align-items: center;
  gap: 16px;
  transition: all 0.3s ease-in-out;
  position: relative;
}

.clause-bar:hover {
  background-color: #e9ecef;
  transform: translateY(-1px);
  box-shadow: 0 2px 6px rgba(0,0,0,0.08);
}

.clause-bar.selected {
  background-color: var(--common-selected-bg);
}

.clause-bar {
  cursor: pointer;
}

.clause-name-box {
  padding: 0 12px;
}

.clause-name {
  font-weight: 500;
  font-size: 16px;
  font-family: var(--common-font-family);
  color: #000000;
}

.clause-annotation-badges {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
}

/* Annotation badge styles (merged from AnnotationBadge) */
.annotation-badge {
  display: flex;
  align-items: center;
  gap: 4px;
  padding: 4px;
  font-size: 15px;
  font-weight: 600;
  transition: all 0.2s ease-in-out;
  cursor: pointer;
}

.type-icon {
  width: 16px;
  height: 16px;
}

.annotation-badge:hover {
  transform: scale(1.05);
  box-shadow: 0 2px 4px rgba(0,0,0,0.1);
}

.clause-content {
  padding-left: 8px;
  overflow: hidden;
}

/* 展开/折叠动画 - 简约淡入淡出 */
.expand-collapse-enter-active,
.expand-collapse-leave-active {
  transition: all 0.25s ease-in-out;
  overflow: hidden;
}

.expand-collapse-enter-from,
.expand-collapse-leave-to {
  opacity: 0;
  transform: translateY(-10px);
  max-height: 0;
}

.expand-collapse-enter-to,
.expand-collapse-leave-from {
  opacity: 1;
  transform: translateY(0);
  max-height: 1000px;
}

.node-annotations {
  display: flex;
  flex-direction: column;
  gap: 12px;
  padding-left: 12px;
  padding-top: 12px;
  border-left: 2px solid var(--common-border-bg);
}

.child-clauses {
  margin-top: 8px;
}

/* Copied and adapted from KnowledgeView */
.annotation-item {
  width: 100%;
}

.annotation-card {
  background-color: var(--common-background);
  padding: 6px 12px;
  width: 100%;
  cursor: pointer;
  transition: all 0.3s ease-in-out;
  position: relative;
}

.annotation-card:hover {
  background-color: #ececed;
  transform: translateY(-2px);
  box-shadow: 0 4px 8px rgba(0,0,0,0.1);
}

.annotation-card.selected {
  background-color: var(--common-selected-bg);
}

.card-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.title-section {
  display: flex;
  align-items: center;
  gap: 12px;
  flex: 1;
}

.type-badge {
  display: flex;
  align-items: center;
  gap: 4px;
  padding: 0 8px;
  font-size: 16px;
  font-weight: 600;
}

.type-text {
  color: #000000;
  font-family: var(--common-font-family);
  font-weight: 500;
  font-size: 16px;
}

.title {
  color: rgba(0, 0, 0, 0.5);
  font-size: 15px;
  font-weight: 700;
  font-family: var(--common-font-family);
}

.actions {
  display: flex;
  gap: 8px;
}

.action-icon {
  width: 20px;
  height: 20px;
  cursor: pointer;
  opacity: 0.7;
  transition: all 0.2s ease-in-out;
}

.action-icon:hover {
  opacity: 1;
  transform: scale(1.1);
}

.description-section {
  margin-top: 3px;
}

.description-row,
.intermediate-result-row {
  display: flex;
  align-items: center;
  gap: 8px;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.description-row:last-child,
.intermediate-result-row:last-child {
  margin-bottom: 0;
}

.row-icon {
  width: 16px;
  height: 16px;
  flex-shrink: 0;
  vertical-align: middle;
}

.description-text {
  font-size: 15px;
  font-family: var(--common-font-family);
  font-weight: 400;
  color: rgba(0, 0, 0, 0.5);
  line-height: 1.5;
  word-break: break-word;
  flex: 1;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.intermediate-result-text {
  font-size: 15px;
  font-family: var(--common-font-family);
  font-weight: 400;
  color: rgba(0, 0, 0, 0.5);
  line-height: 1.5;
  /* word-break: break-word; */
  flex: 1;
  white-space: normal;
  overflow: hidden;
  text-overflow: ellipsis;
  /* overflow-wrap: break-word; */
}

.intermediate-result-text strong {
  font-weight: 700;
  color: #495057;
}

.intermediate-result-text.loading {
  color: rgba(0, 0, 0, 0.5);
  font-style: italic;
}
</style>
