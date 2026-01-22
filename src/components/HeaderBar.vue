<template>
  <div class="header-bar">
    <div class="titlesection-title">
      Cerebra
    </div>
    <div class="database-name">
      Database:
    </div>
    <div class="select-wrapper">
      <a-select
        v-if="!databaseStore.loading"
        v-model:value="selectedDb"
        @change="onDatabaseChange"
        class="switch-database"
        :options="databaseOptions"
        placeholder="Select Database"
        size="middle"
      />
      <div v-else class="loading-spinner"></div>
    </div>
    <div v-if="databaseStore.error" class="error-message">
      {{ databaseStore.error }}
    </div>
    <div class="view-switcher" @click="uiStore.toggleView">
      <img v-if="uiStore.currentView === 'main'" src="@/assets/arrow-left.svg" class="arrow-icon" />
      <img v-else src="@/assets/arrow-right.svg" class="arrow-icon" />
      <span v-if="uiStore.currentView === 'main'">Modify Data Dictionary...</span>
      <span v-else>Start Code Editing...</span>
    </div>
    <div class="extract-knowledge-wrapper" v-if="uiStore.currentView === 'dataDictionary'">
      <a-button
          :loading="isBtnFreeze"
          :disabled="isBtnFreeze"
          @click="handleMenuClick({ key: 'c' })"
        >
        Extract Knowledge
      </a-button>
      <!-- <a-dropdown :trigger="['hover']" placement="bottomRight">
        <a-button
          :loading="isBtnFreeze"
          :disabled="isBtnFreeze"
        >
          {{ textOnBtn }}
          <DownOutlined />
        </a-button>
        <template #overlay>
          <a-menu @click="handleMenuClick">
            <a-menu-item key="i" :disabled="isBtnFreeze">
              Extract from Scratch
            </a-menu-item>
            <a-menu-item key="c" :disabled="isBtnFreeze">
              Continue Extraction
            </a-menu-item>
          </a-menu>
        </template>
      </a-dropdown> -->
    </div>
    <!-- 历史记录导航按钮 -->
    <div class="history-navigation" v-if="uiStore.currentView !== 'dataDictionary'">
      <button
        @click="sqlStore.goBack()"
        :disabled="!sqlStore.canGoBack()"
        class="history-btn"
        title="Go Back"
      >
        <img src="@/assets/undo.svg" alt="Back" />
      </button>
      <button
        @click="sqlStore.goForward()"
        :disabled="!sqlStore.canGoForward()"
        class="history-btn"
        title="Go Forward"
      >
        <img src="@/assets/redo.svg" alt="Forward" />
      </button>
    </div>
  </div>
</template>

<script lang="ts" setup>
import { onMounted, ref, watch, computed } from 'vue';
import { DownOutlined } from '@ant-design/icons-vue';
import { message } from 'ant-design-vue';
import { useDatabaseStore } from '@/stores/databaseStore';
import { useUIStore } from '@/stores/uiStore';
import { CerebraAPI } from '@/api/httpClient';
import { useSQLStore } from '@/stores/sqlStore';

const databaseStore = useDatabaseStore();
const uiStore = useUIStore();
const sqlStore = useSQLStore();
const selectedDb = ref<string | null>(null);
const extractKnowMode = ref<"idle" | "extracting" | "encoding">("idle");

// 将数据库列表转换为Ant Design Select需要的格式
const databaseOptions = computed(() => {
  return databaseStore.databases.map(db => ({
    value: db.name,
    label: db.name
  }));
});

onMounted(() => {
  databaseStore.fetchDatabases();
});

watch(() => databaseStore.selectedDatabase, (newVal) => {
  selectedDb.value = newVal;
});

const onDatabaseChange = (value: string) => {
  if (value) {
    databaseStore.selectDatabase(value);
  }
};

const isBtnFreeze = computed(() => {
  return extractKnowMode.value !== 'idle';
});

const textOnBtn = computed(() => {
  if (extractKnowMode.value === 'idle') {
    return 'Extract Knowledge';
  } else if (extractKnowMode.value === 'extracting') {
    return 'Extracting Knowledge...';
  } else {
    return 'Encoding Knowledge...';
  }
});

const handleMenuClick = async ({ key }: { key: string }) => {
  extractKnowMode.value = "extracting";
  try {
    const mode = key as 'i' | 'c';
    await CerebraAPI.extKnow(mode);
    // message.success(`Knowledge extraction completed successfully with mode: ${mode}`);

    extractKnowMode.value = "encoding";
    await CerebraAPI.encodeKnow();
    message.success('Knowledge extraction completed successfully.');
  } catch (error) {
    console.error('Extract knowledge failed:', error);
    message.error('Knowledge extraction or encoding failed. Please try again.');
  } finally {
    extractKnowMode.value = "idle";
  }
};

</script>

<style scoped>
.header-bar {
  display: flex;
  flex-direction: row;
  justify-content: left;
  align-items: center;
  padding: 16px;
  font-size: 18px;
  font-family: var(--common-font-family);
  font-weight: 500;
  background-color: #eeeeee;
  width: 100%;
  box-sizing: border-box;
  position: relative;
}

.titlesection-title {
  font-size: 24px;
  font-weight: bold;
}

.database-name {
  margin-left: 20%;
}

.switch-database {
  width: fit-content;
  min-width: 160px;
}

.switch-database :deep(.ant-select-selection-item) {
  font-size: 15px;
  font-family: var(--common-font-family);
  width: fit-content;
  min-width: 50px;
}

.select-wrapper {
  margin-left: 20px;
  position: relative;
}

.loading-spinner {
  border: 4px solid rgba(0, 0, 0, 0.1);
  border-left-color: #333;
  border-radius: 50%;
  width: 20px;
  height: 20px;
  animation: spin 1s linear infinite;
}

@keyframes spin {
  to {
    transform: rotate(360deg);
  }
}

.error-message {
  margin-left: 20px;
  color: red;
  font-size: 15px;
}

.view-switcher {
  margin-left: 40px;
  cursor: pointer;
  display: flex;
  align-items: center;
}

.arrow-icon {
  width: 25px;
  height: 25px;
  margin: 0 8px;
}

.extract-knowledge-wrapper {
  margin-left: auto;
  margin-right: 20px;
}

.history-navigation {
  display: flex;
  gap: 8px;
  margin-left: auto;
  margin-right: 20px;
}

.history-btn {
  background-color: #f0f0f0;
  border: 1px solid #d9d9d9;
  border-radius: 4px;
  padding: 4px;
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  width: 32px;
  height: 32px;
  transition: all 0.2s;
}

.history-btn:hover:not(:disabled) {
  background-color: #f4f4f4;
  border-color: #d6d6d6;
}

.history-btn:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.history-btn img {
  width: 16px;
  height: 16px;
}
</style>
