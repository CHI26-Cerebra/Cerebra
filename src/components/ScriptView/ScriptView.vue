<script setup lang="ts">
import { ref } from 'vue';
import CodeEditor from './CodeEditor.vue';
import FlowChart from './FlowChart.vue';
import { useSQLStore } from '../../stores/sqlStore';

const sqlStore = useSQLStore();

// 当前显示的组件类型
const currentView = ref<'code' | 'flowchart'>('flowchart');
const flowChartRef = ref<InstanceType<typeof FlowChart> | null>(null)

// 切换视图
const switchView = () => {
  currentView.value = currentView.value === 'flowchart' ? 'code' : 'flowchart';
};

// 保存功能
const handleSave = () => {
  // 这里可以添加保存逻辑
  console.log('save');
};

// 重置布局
const handleReset = () => {
  flowChartRef.value?.resetLayout()
}
</script>

<template>
  <div class="script-view">
    <div class="script-header">
      <h3 class="section-title">Script View</h3>
      <div class="header-buttons">
        <button v-if="currentView === 'flowchart'" class="btn" @click="handleReset">
          <img src="../../assets/reset.svg" alt="Reset" class="btn-icon" />
          Reset
        </button>
        <button class="btn" @click="handleSave">
          <img src="../../assets/save.svg" alt="Save" class="btn-icon" />
          Save
        </button>
        <button class="btn" @click="switchView">
          <img src="../../assets/switch.svg" alt="Switch" class="switch-icon" />
          Switch to {{ currentView === 'code' ? 'Flow Chart' : 'Code Editor' }}
        </button>
      </div>
    </div>

    <!-- 动态组件切换 -->
    <CodeEditor
      v-if="currentView === 'code'"
      :sql="sqlStore.sqlResult?.sql_script || ''"
      :annotations="sqlStore.sqlResult?.annotations || []"
    />
    <FlowChart v-else ref="flowChartRef" />
  </div>
</template>

<style scoped>
.script-view {
  width: 100%;
  height: 100%;
  display: flex;
  flex-direction: column;
}

.script-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 5px;
}

.section-title {
  margin: 0;
}

.btn-icon {
  width: 16px;
  height: 12px;
}

.switch-icon {
  width: 16px;
  height: 16px;
}
</style>
