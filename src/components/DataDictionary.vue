<template>
  <div class="data-dictionary-container">
    <div class="data-dictionary-view">
      <div class="left-panel">
        <div class="section-header">
          <h3 class="section-title">Tables</h3>
          <a-button 
            @click="generateAllDescriptions" 
            :disabled="isGenerating"
          >
            {{ isGenerating ? 'Generating...' : 'Generate All' }}
          </a-button>
        </div>
        <div class="content">
          <div
            v-for="table in tables"
            :key="table.table_name"
            class="table-card"
            :class="{
              selected: selectedTableName === table.table_name,
              generating: generatingTables.has(table.table_name),
              updated: recentlyUpdatedTables.has(table.table_name)
            }"
            @click="!generatingTables.has(table.table_name) && (selectedTableName = table.table_name)"
            @mouseover="hoveredTable = table.table_name"
            @mouseleave="hoveredTable = null"
          >
            <div class="card-title">{{ capitalizeFirstLetter(table.table_name) }}</div>
            <div class="card-shape">{{ table.num_rows }} rows x {{ table.columns.length }} columns</div>
            <div class="card-columns">{{ table.columns.join(', ') }}</div>
            <img
              v-if="hoveredTable === table.table_name && !generatingTables.has(table.table_name)"
              :src="magicWandIcon"
              class="magic-icon-table"
              alt="Generate Description"
              @click.stop="generateSingleDescription(table.table_name)"
            />
          </div>
          <div v-if="!tables.length" class="no-data">
            No tables found in the selected database.
          </div>
        </div>
      </div>
      <div class="right-panel">
        <div class="section-header">
          <h3 class="section-title data-description-title">Data Descriptions</h3>
        </div>
        <div v-if="selectedTableSample" class="content">
          <div class="table-container">
            <table class="data-table">
              <thead>
                <tr>
                  <th
                    v-for="col in selectedTableSample.columns"
                    :key="col"
                    @mouseover="hoveredColumn = col"
                    @mouseleave="hoveredColumn = null"
                    :class="{ 'hover-active': hoveredColumn === col }"
                    @click="handleHeaderClick(col)"
                  >
                    <div class="header-content">
                      <img :src="getColumnTypeIcon(col)" class="type-icon" alt="Column Type" />
                      <span>{{ col }}</span>
                      <img
                        v-if="hoveredColumn === col"
                        :src="magicWandIcon"
                        class="magic-icon"
                        alt="Magic Wand"
                        @click.stop="handleMagicWandClick(col)"
                      />
                    </div>
                  </th>
                </tr>
                <tr>
                  <th
                    v-for="col in selectedTableSample.columns"
                    :key="col + '-desc'"
                    @mouseover="hoveredColumn = col"
                    @mouseleave="hoveredColumn = null"
                    :class="{ 'hover-active': hoveredColumn === col }"
                  >
                    <div style="width: 100%;">
                      <div
                        v-if="editingColumn !== col"
                        class="description-text"
                        :class="{
                          'editable': !refiningColumns.has(col),
                          'editing': editingColumn === col
                        }"
                        @dblclick="startEditing(col)"
                      >
                        <div v-if="getColumnDescription(col).column_description || getColumnDescription(col).value_description">
                          <span v-if="getColumnDescription(col).column_description">{{ getColumnDescription(col).column_description }}</span>
                          <span v-if="getColumnDescription(col).value_description">{{ getColumnDescription(col).value_description }}</span>
                        </div>
                      </div>
                      <a-textarea
                        v-else
                        v-model:value="editingText"
                        :rows="3"
                        :disabled="refiningColumns.has(col)"
                        class="description-editor"
                        @blur="handleBlur"
                        @keydown="handleKeydown"
                        auto-size
                      />
                    </div>
                  </th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="(row, rowIndex) in selectedTableSample.samples" :key="rowIndex">
                  <td v-for="(cell, cellIndex) in row" :key="cellIndex">{{ cell }}</td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>
        <div v-else class="content no-data">
          <p>Select a table to view its data.</p>
        </div>
      </div>
    </div>

    <!-- 确认对话框 -->
    <a-modal
      v-model:open="showConfirmModal"
      title="Confirm Save"
      :ok-text="'Save'"
      :cancel-text="'Cancel'"
      @ok="handleConfirmSave"
      @cancel="handleCancelSave"
      class="confirm-modal"
    >
      <p>You have unsaved changes, do you want to save?</p>
    </a-modal>
  </div>
</template>

<script lang="ts" setup>
import { ref, computed, watch } from 'vue';
import { useDatabaseStore } from '@/stores/databaseStore';
import iconNumerical from '@/assets/icon-numerical.svg';
import iconCategorical from '@/assets/icon-categorical.svg';
import magicWandIcon from '@/assets/icon-magic-wand.svg';
import { CerebraAPI } from '@/api/httpClient';

const databaseStore = useDatabaseStore();

const dataDictionary = computed(() => databaseStore.dataDictionary);
const tables = computed(() => dataDictionary.value?.sample || []);
const selectedTableName = ref<string | null>(null);
const hoveredColumn = ref<string | null>(null);
const hoveredTable = ref<string | null>(null);
const generatingTables = ref<Set<string>>(new Set());
const recentlyUpdatedTables = ref<Set<string>>(new Set());

// 新增的编辑相关状态
const editingColumn = ref<string | null>(null);
const editingText = ref<string>('');
const refiningColumns = ref<Set<string>>(new Set());

// 确认对话框状态
const showConfirmModal = ref(false);
const confirmCallback = ref<(() => void) | null>(null);

const isGenerating = computed(() => generatingTables.value.size > 0);

watch(tables, (newTables) => {
  if (newTables.length > 0 && !newTables.some(t => t.table_name === selectedTableName.value)) {
    selectedTableName.value = newTables[0].table_name;
  } else if (newTables.length === 0) {
    selectedTableName.value = null;
  }
}, { immediate: true });

const selectedTableSample = computed(() => {
  if (!selectedTableName.value || !dataDictionary.value) return null;
  return dataDictionary.value.sample.find(t => t.table_name === selectedTableName.value);
});

const selectedTableDescription = computed(() => {
  if (!selectedTableName.value || !dataDictionary.value) return null;
  return dataDictionary.value.description[selectedTableName.value];
});

const capitalizeFirstLetter = (str: string) => {
  if (!str) return str;
  return str.charAt(0).toUpperCase() + str.slice(1);
};

const getColumnDescription = (columnName: string) => {
  if (!selectedTableDescription.value) return { column_description: '', value_description: '' };

  const desc = selectedTableDescription.value.find(c => c.column_name.trim().toLowerCase() === columnName.trim().toLowerCase());
  if (!desc) return { column_description: '', value_description: '' };

  const res_col = desc.column_description ? (desc.column_description.endsWith(".") ? desc.column_description : (desc.column_description+'.')) : '';
  const res_val = desc.value_description ? (res_col ? (' '+desc.value_description) : desc.value_description) : '';
  return {
    column_description: res_col,
    value_description: res_val
  };
};

const getColumnTypeIcon = (columnName: string) => {
  if (!selectedTableSample.value) return '';
  const colIndex = selectedTableSample.value.columns.indexOf(columnName);
  if (colIndex === -1) return '';
  const colType = selectedTableSample.value.column_types[colIndex];
  return colType === 'numerical' ? iconNumerical : iconCategorical;
};

const handleHeaderClick = (columnName: string) => {
  console.log(`Column header '${columnName}' clicked.`);
};

const triggerUpdateAnimation = (tableName: string) => {
  recentlyUpdatedTables.value.add(tableName);
  setTimeout(() => {
    recentlyUpdatedTables.value.delete(tableName);
  }, 1000); // 动画持续1秒
};

const generateSingleDescription = async (tableName: string) => {
  if (generatingTables.value.has(tableName)) return;

  generatingTables.value.add(tableName);
  try {
    await CerebraAPI.genSchemaExpTable(tableName);
    await databaseStore.fetchDataDictionary(); // 重新获取数据
    triggerUpdateAnimation(tableName);
  } catch (error) {
    console.error(`Error generating description for table ${tableName}:`, error);
    // 在这里可以添加用户提示，例如使用一个toast通知
  } finally {
    generatingTables.value.delete(tableName);
  }
};

const generateAllDescriptions = async () => {
  const allTableNames = tables.value.map(t => t.table_name);
  if (allTableNames.length === 0) return;

  // 将所有表标记为生成中
  allTableNames.forEach(name => generatingTables.value.add(name));

  for (const tableName of allTableNames) {
    try {
      await CerebraAPI.genSchemaExpTable(tableName);
      await databaseStore.fetchDataDictionary(); // 每次成功后都刷新
      triggerUpdateAnimation(tableName);
    } catch (error) {
      console.error(`Error generating description for table ${tableName}:`, error);
    } finally {
      // 无论成功或失败，都将表从生成中集合里移除
      generatingTables.value.delete(tableName);
    }
  }
};

// 新增的编辑相关方法
const startEditing = (columnName: string) => {
  if (refiningColumns.value.has(columnName)) return; // 如果正在精炼中，不允许编辑

  const desc = getColumnDescription(columnName);
  let text = '';
  if (desc.column_description) {
    text += desc.column_description;
  }
  if (desc.column_description && desc.value_description) {
    text += '\n';
  }
  if (desc.value_description) {
    text += desc.value_description;
  }
  editingText.value = text;
  editingColumn.value = columnName;
};

const saveEdit = async (columnName: string) => {
  if (!selectedTableName.value) {
    cancelEdit();
    return;
  }

  // 检查是否有实际修改
  if (!hasUnsavedChanges()) {
    cancelEdit();
    return;
  }

  const newDescription = editingText.value.trim();
  refiningColumns.value.add(columnName);

  try {
    const refineResult = await CerebraAPI.refineSchema(selectedTableName.value, columnName, newDescription);
    // 直接使用后端返回的值更新本地数据
    if (refineResult && dataDictionary.value) {
      const tableDesc = dataDictionary.value.description[selectedTableName.value];
      if (tableDesc) {
        const colIndex = tableDesc.findIndex(c => c.column_name.trim().toLowerCase() === columnName.trim().toLowerCase());
        if (colIndex !== -1) {
          tableDesc[colIndex] = refineResult;
        }
      }
    }
  } catch (error) {
    console.error(`Error refining schema for column ${columnName}:`, error);
  } finally {
    refiningColumns.value.delete(columnName);
    cancelEdit();
  }
};

const cancelEdit = () => {
  editingColumn.value = null;
  editingText.value = '';
};

const handleMagicWandClick = (columnName: string) => {
  // 如果当前正在编辑其他列，询问用户是否保存
  if (editingColumn.value && editingColumn.value !== columnName && hasUnsavedChanges()) {
    showConfirmDialog(() => {
      saveEdit(editingColumn.value!);
      startEditing(columnName);
    });
  } else {
    // 魔法棒点击时自动开始编辑
    startEditing(columnName);
  }
};

const handleKeydown = (event: KeyboardEvent) => {
  if (event.key === 'Enter' && !event.shiftKey) {
    event.preventDefault();
    if (editingColumn.value && hasUnsavedChanges()) {
      showConfirmDialog(() => {
        saveEdit(editingColumn.value!);
      });
    } else {
      cancelEdit();
    }
  } else if (event.key === 'Escape') {
    cancelEdit();
  }
};

const handleBlur = () => {
  // 点击其他地方时，如果有未保存的修改，询问用户是否保存
  if (editingColumn.value && hasUnsavedChanges()) {
    showConfirmDialog(() => {
      saveEdit(editingColumn.value!);
    });
  } else {
    cancelEdit();
  }
};

const showConfirmDialog = (callback: () => void) => {
  confirmCallback.value = callback;
  showConfirmModal.value = true;
};

const handleConfirmSave = () => {
  if (confirmCallback.value) {
    confirmCallback.value();
  }
  showConfirmModal.value = false;
  confirmCallback.value = null;
};

const handleCancelSave = () => {
  cancelEdit();
  showConfirmModal.value = false;
  confirmCallback.value = null;
};

const hasUnsavedChanges = () => {
  if (!editingColumn.value) return false;

  const originalDesc = getColumnDescription(editingColumn.value);
  let originalText = '';
  if (originalDesc.column_description) {
    originalText += originalDesc.column_description;
  }
  if (originalDesc.column_description && originalDesc.value_description) {
    originalText += '\n';
  }
  if (originalDesc.value_description) {
    originalText += originalDesc.value_description;
  }

  return editingText.value.trim() !== originalText.trim();
};

</script>

<style scoped>
.data-dictionary-container {
  width: 100%;
  height: 100%;
}

.data-dictionary-view {
  flex: 1;
  display: flex;
  gap: 16px;
  padding-left: 16px;
  padding-right: 16px;
  overflow: hidden;
  box-sizing: border-box;
}

.left-panel, .right-panel {
  flex-shrink: 0;
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 16px;
}

.left-panel {
  width: 22.6%; /* Align with the header */
}

.right-panel {
  flex: 1;
  max-height: 93vh;
  overflow: hidden;
}

.section-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 8px;
}

.section-title {
  margin: 0;
  line-height: 1;
}

.data-description-title {
  margin: 6px 0;
  line-height: 1;
}

.generate-all-btn {
  padding: 4px 8px;
  font-size: 15px;
  cursor: pointer;
}
.generate-all-btn:disabled {
  cursor: not-allowed;
  opacity: 0.6;
}

.content {
  flex: 1;
  overflow-y: auto;
}

.table-card {
  background-color: var(--common-background);
  padding: 12px;
  margin-bottom: 8px;
  cursor: pointer;
  transition: all 0.3s ease-in-out;
  position: relative;
}

.table-card.generating {
  cursor: not-allowed;
  opacity: 0.7;
}

.table-card.generating .card-title {
  color: rgba(0, 0, 0, 0.5);
}

.table-card.generating .card-shape {
  color: rgba(0, 0, 0, 0.5);
}

.table-card.generating .card-columns {
  color: rgba(102, 102, 102, 0.5);
}

.table-card.updated {
  animation: flash-green 1s ease-out;
}

@keyframes flash-green {
  0% { background-color: #161716; }
  100% { background-color: #f0f0f0; }
}


.table-card:not(.selected):not(.generating):hover {
  background-color: #d6d6d6;
  transform: translateY(-2px);
  box-shadow: 0 4px 8px rgba(0,0,0,0.1);
}

.table-card.selected {
  background-color: var(--common-selected-bg);
}

.card-title {
  font-weight: 700;
  font-size: 16px;
  font-family: var(--common-font-family);
  color: #000000;
}

.card-shape, .card-columns {
  font-size: 16px;
  font-family: var(--common-font-family);
  font-weight: 400;
  color: rgb(102, 102, 102);
  margin-top: 4px;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.card-shape {
  color: #000000;
}

.magic-icon-table {
  width: 20px;
  height: 20px;
  position: absolute;
  top: 10px;
  right: 10px;
  cursor: pointer;
  transition: transform 0.2s;
}
.magic-icon-table:hover {
  transform: scale(1.2);
}

.table-container {
  flex: 1;
  overflow: auto;
  background: var(--common-background);
}

/* A patch of the table.css */
.data-table {
  min-width: 100%;
}

.data-table th {
  min-width: 300px;
  width: 300px;
}

.data-table th.hover-active {
   background-color: white;
}

.header-content {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
}

.type-icon {
  width: 16px;
  height: 16px;
}

.magic-icon {
  width: 16px;
  height: 16px;
  position: absolute;
  right: 10px;
  cursor: pointer;
  transition: transform 0.2s;
}

.magic-icon:hover {
  transform: scale(1.2);
}

.description-text {
  font-weight: 400;
  font-size: 15px;
  word-wrap: break-word;
  white-space: normal;
  min-height: 20px;
  padding: 4px;
  border-radius: 4px;
  transition: background-color 0.2s;
}

.description-text.editable {
  cursor: pointer;
}

.description-text.editable:hover {
  background-color: #f5f5f5;
}

.description-text.editing {
  background-color: #f5f5f5;
  border: 1px solid #d9d9d9;
  border-radius: 4px;
}

.description-editor {
  width: 100%;
  box-sizing: border-box;
  border: 1px solid #d9d9d9;
  border-radius: 4px;
  font-size: 15px;
  line-height: 1.5;
  resize: none;
  min-width: 0;
}

.description-editor:focus {
  border-color: #262626;
  box-shadow: 0 0 0 2px rgba(38, 38, 38, 0.2);
  outline: none;
}

.description-editor:disabled {
  background-color: #f5f5f5;
  cursor: not-allowed;
  opacity: 0.6;
}

.no-data {
  text-align: center;
  color: #888;
  margin-top: 20px;
}

/* Ant Design 样式覆盖 */
:deep(.ant-input) {
  font-size: 15px;
  font-family: Roboto;
  line-height: 1.5;
  border: 1px solid #d9d9d9;
  border-radius: 4px;
  transition: all 0.3s;
}

:deep(.ant-input:focus) {
  border-color: #262626;
  box-shadow: 0 0 0 2px rgba(38, 38, 38, 0.2);
}

:deep(.ant-input:disabled) {
  background-color: #f5f5f5;
  cursor: not-allowed;
  opacity: 0.6;
}

/* 确认对话框样式 */
:deep(.confirm-modal .ant-modal-content) {
  border-radius: 8px;
  box-shadow: 0 4px 12px rgba(0, 0, 0, 0.15);
  background-color: #ffffff;
}

:deep(.confirm-modal .ant-modal-header) {
  border-bottom: 1px solid #e8e8e8;
  padding: 16px 24px;
  background-color: #fafafa;
}

:deep(.confirm-modal .ant-modal-title) {
  font-size: 16px;
  font-weight: 600;
  color: #262626;
}

:deep(.confirm-modal .ant-modal-body) {
  padding: 24px;
  font-size: 15px;
  color: #595959;
  background-color: #ffffff;
}

:deep(.confirm-modal .ant-modal-footer) {
  border-top: 1px solid #e8e8e8;
  padding: 10px 16px;
  background-color: #fafafa;
}

:deep(.confirm-modal .ant-btn) {
  border-radius: 6px;
  font-size: 15px;
  height: 32px;
  padding: 4px 15px;
}

:deep(.confirm-modal .ant-btn-primary) {
  background-color: #262626;
  border-color: #262626;
  color: #ffffff;
}

:deep(.confirm-modal .ant-btn-primary:hover) {
  background-color: #434343;
  border-color: #434343;
  color: #ffffff;
}

:deep(.confirm-modal .ant-btn-default) {
  border-color: #d9d9d9;
  color: #595959;
  background-color: #ffffff;
}

:deep(.confirm-modal .ant-btn-default:hover) {
  border-color: #262626;
  color: #262626;
  background-color: #ffffff;
}
</style>
