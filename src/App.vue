<script setup lang="ts">
import HeaderBar from './components/HeaderBar.vue';
import InputSection from './components/InputSection.vue';
import KnowledgeView from './components/knowledge/KnowledgeView.vue';
import ScriptView from './components/ScriptView/ScriptView.vue';
import DataView from './components/DataView.vue';
import DataDictionary from './components/DataDictionary.vue';
import { useUIStore } from '@/stores/uiStore';
import { ref, watch } from 'vue';

const uiStore = useUIStore();
const transitionName = ref('');

watch(() => uiStore.currentView, (newView, oldView) => {
  if (oldView) {
    transitionName.value = newView === 'main' ? 'slide-right' : 'slide-left';
  }
});
</script>

<template>
  <div class="app">
    <HeaderBar class="header-bar"/>
    <div class="content-wrapper">
      <transition :name="transitionName">
        <div v-if="uiStore.currentView === 'main'" class="main-content view" key="main">
          <!-- 左侧区域 -->
          <div class="left-panel">
            <InputSection class="input-section"/>
            <ScriptView class="script-view"/>
            <DataView class="data-view"/>
          </div>

          <!-- 右侧区域 -->
          <div class="right-panel">
            <KnowledgeView class="knowledge-view"/>
          </div>
        </div>
        <DataDictionary v-else class="view" key="dataDictionary" />
      </transition>
    </div>
  </div>
</template>

<style scoped>
.app {
  width: 100%;
  height: 100%;
  display: flex;
  flex-direction: column;
}

.header-bar {
  width: 100%;
  height: 6%;
  flex-shrink: 0;
}

.content-wrapper {
  flex: 1;
  position: relative;
  overflow: hidden;
}

.view {
  position: absolute;
  width: 100%;
  height: 100%;
}

.main-content {
  display: flex;
  gap: 20px;
  padding: 10px 16px;
  box-sizing: border-box;
}

.left-panel {
  display: flex;
  width: calc(52% - 10px);
  flex-direction: column;
}

.input-section {
  flex-shrink: 0;
}

.knowledge-view {
  flex: 1;
  min-height: 0;
}

.right-panel {
  display: flex;
  width: calc(48% - 10px);
  flex-direction: column;
}

.script-view {
  height: 60%;
  min-height: 0;
}

.data-view {
  height: 40%;
  min-height: 0;
}

.slide-left-enter-active,
.slide-left-leave-active,
.slide-right-enter-active,
.slide-right-leave-active {
  transition: transform 0.3s ease-in-out;
}

.slide-left-enter-from {
  transform: translateX(100%);
}
.slide-left-leave-to {
  transform: translateX(-100%);
}

.slide-right-enter-from {
  transform: translateX(-100%);
}
.slide-right-leave-to {
  transform: translateX(100%);
}
</style>
