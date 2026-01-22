<script setup lang="ts">
// DataView组件
import { ref, computed, onMounted, onUnmounted } from 'vue'
import { eventBus } from '../utils/eventBus'
import { useSQLStore } from '../stores/sqlStore'
import { convertTableDataToObjects } from '../utils/utils'

// 获取store
const sqlStore = useSQLStore()

// 响应式数据
const tableData = ref<Record<string, string | number | null>[]>([])
const tableName = ref<string>('')
const hasData = ref(false)
const isMergedOrderLimit = ref(false)
const limitRowCount = ref(0)

// 获取可选的query列表
const queryOptions = computed(() => {
  if (!sqlStore.sqlResult) return []

  return sqlStore.sqlResult.flow_chart.nodes
    .filter(node => node.type === 'subquery' || node.type === 'table')
    .map(node => ({
      value: node.name,
      label: node.name
    }))
})

// 动态获取列配置
const columns = computed(() => {
  if (tableData.value.length === 0) return []

  const firstRow = tableData.value[0]
  return Object.keys(firstRow).map(key => ({
    key,
    label: key,
    width: 'auto'
  }))
})

// 处理表格数据事件
const handleTableData = (_data: EventData) => {
  const data = _data as TableSampleValue;
  tableName.value = data.table_name
  hasData.value = data.samples.length > 0

  // 检查是否是合并后的order+limit（通过表名包含"+"来判断）
  isMergedOrderLimit.value = data.table_name.includes('+') && 
                             data.table_name.toLowerCase().includes('order') && 
                             data.table_name.toLowerCase().includes('limit')

  // 如果是合并的order+limit，使用limit_rows信息
  if (isMergedOrderLimit.value && data.limit_rows !== undefined) {
    limitRowCount.value = data.limit_rows
  } else {
    limitRowCount.value = 0
  }

  // 使用工具函数将二维数组转换为对象数组
  tableData.value = convertTableDataToObjects(data)
}

// 处理query选择变化
const onQueryChange = (value: string) => {
  if (!value) return

  // 查找选中的节点
  const selectedNode = sqlStore.sqlResult?.flow_chart.nodes.find(node => node.name === value)
  if (selectedNode && selectedNode.table_info) {
    eventBus.emit('table_data', selectedNode.table_info)
  }
}

// 格式化单元格内容
const formatCellValue = (value: string | number | null | undefined) => {
  if (value === null || value === undefined) return '-'
  if (typeof value === 'number') return value.toLocaleString()
  return String(value)
}

// 判断某一行是否应该显示为淡色（超出limit范围）
const isRowDimmed = (rowIndex: number) => {
  if (!isMergedOrderLimit.value) return false
  return rowIndex >= limitRowCount.value
}

// 监听事件总线
onMounted(() => {
  eventBus.on('table_data', handleTableData)
})

onUnmounted(() => {
  eventBus.off('table_data', handleTableData)
})
</script>

<template>
  <div class="data-view">
    <div class="header-section">
        <h3 class="section-title">Data View</h3>
        <div v-if="queryOptions.length > 0" class="query-selector">
          <span class="query-label">Current query:</span>
          <a-select
            v-model:value="tableName"
            @change="onQueryChange"
            :options="queryOptions"
            placeholder="Select Query"
            size="middle"
            class="custom-select"
          />
        </div>
    </div>

    <div v-if="hasData" class="table-container">
      <table class="data-table">
        <thead>
          <tr>
            <th v-for="column in columns" :key="column.key">
              {{ column.label }}
            </th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="(row, index) in tableData" :key="index" :class="{ 'dimmed-row': isRowDimmed(index) }">
            <td v-for="column in columns" :key="column.key">
              {{ formatCellValue(row[column.key]) }}
            </td>
          </tr>
        </tbody>
      </table>
    </div>

    <div v-else class="empty-background"></div>
  </div>
</template>

<style scoped>
.data-view {
  margin-top: 10px;
  width: 100%;
  height: 100%;
  display: flex;
  flex-direction: column;
}

.header-section {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 5px;
}

.section-title {
  margin: 0;
  line-height: 1;
}

.query-selector {
  display: flex;
  align-items: center;
  gap: 12px;
  font-size: 16px;
}

.custom-select {
  width: fit-content;
  min-width: 160px;
}

.custom-select :deep(.ant-select-selection-item) {
  font-size: 15px;
  font-family: var(--common-font-family);
}

.query-label {
  color: #000000;
  font-weight: 500;
  font-family: var(--common-font-family);
}

.empty-background {
  flex: 1;
  background-color: var(--common-background);
}

.table-container {
  flex: 1;
  overflow: auto;
  background: var(--common-background);
}
</style>
