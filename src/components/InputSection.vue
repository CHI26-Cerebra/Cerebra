<script setup lang="ts">
import { ref, onMounted, nextTick } from 'vue';
import { message } from 'ant-design-vue';
import { useSQLStore } from '../stores/sqlStore';
import { CerebraAPI } from '@/api/httpClient';

const inputValue = ref("");
const textareaRef = ref<HTMLTextAreaElement>();
const sqlStore = useSQLStore();

// 三种模式状态（来自 KnowledgeView 回传）
const currentMode = ref<KnowledgeMode>('view');
const selectedNode = ref<string | null>(null);
const selectedAnnotations = ref<string[]>([]);

// 三种模式的轻历史：输入、选择
const histories = ref<Array<{ mode: KnowledgeMode; input: string; selectedNode: string | null; selectedAnnotations: string[] }>>([
  { mode: 'view', input: inputValue.value, selectedNode: null, selectedAnnotations: [] },
  { mode: 'modify', input: inputValue.value, selectedNode: null, selectedAnnotations: [] },
  { mode: 'delete', input: inputValue.value, selectedNode: null, selectedAnnotations: [] },
  { mode: 'add', input: inputValue.value, selectedNode: null, selectedAnnotations: [] },
]);

const getHistory = (mode: KnowledgeMode) => histories.value.find(h => h.mode === mode)!;

const saveCurrentToHistory = () => {
  const h = getHistory(currentMode.value);
  h.input = inputValue.value;
  h.selectedNode = selectedNode.value;
  h.selectedAnnotations = [...selectedAnnotations.value];
};

const restoreFromHistory = (mode: KnowledgeMode) => {
  const h = getHistory(mode);
  inputValue.value = h.input;
  selectedNode.value = h.selectedNode;
  selectedAnnotations.value = [...h.selectedAnnotations];
  nextTick(() => handleInput());
};

const handleInput = () => {
  if (textareaRef.value) {
    textareaRef.value.style.height = 'auto';
    const newHeight = textareaRef.value.scrollHeight;
    // 计算5行的最大高度：行高1.4 * 字体大小20px * 5行 = 140px
    const maxHeight = 140;
    textareaRef.value.style.height = Math.min(newHeight, maxHeight) + 'px';
  }
};

const handleConfirmModify = async (user_inst: string) => {
	if (!selectedNode.value) {
		message.warning('Please select a subquery node first.');
		return;
	}

	let loadingMsg: (() => void) | null = null;
	try {
		loadingMsg = message.loading("Modifying knowledge...", 0);
		// 从annotationKey中提取index，转换为number[]
		const annotationIndices = selectedAnnotations.value.map(key => {
			const parts = key.split('-');
			return parseInt(parts[parts.length - 1]);
		});

		const refined_sql = await sqlStore.fetchModifiedKnowledge(
			user_inst,
			selectedNode.value,
			annotationIndices
		);
		loadingMsg();

		if (refined_sql) {
			let genAnnoLoading: (() => void) | null = null;
			try {
				genAnnoLoading = message.loading("Regenerating Graph with modified knowledge...", 0);

				// 从历史记录中获取当前的retrieve_res和keywords
				const currentHistoryItem = sqlStore.history[sqlStore.currentHistoryIndex];
				const retrieve_res = currentHistoryItem?.retrieve_res || [];
				const keywords = currentHistoryItem?.keywords || [];

				const result = await CerebraAPI.genAnno(user_inst, retrieve_res, refined_sql);
				genAnnoLoading();

				// 2. 保存到历史记录并生成新的flowchart
				// 使用历史记录中的retrieve_res和keywords，保持上下文一致性
				await sqlStore.fetchSQLResult(user_inst, retrieve_res, refined_sql, result, keywords);

				message.success("SQL regenerated successfully with modified knowledge!");

				// 3. 可选：清空修改模式状态，让用户看到新的结果
				// 这里可以通过事件通知KnowledgeView退出修改模式
				window.dispatchEvent(new CustomEvent('exitModifyMode'));
			} catch (error) {
				if (genAnnoLoading) genAnnoLoading();
				message.error('Failed to regenerate SQL: ' + (error instanceof Error ? error.message : 'Unknown error'));
			}
		}
	} catch (error) {
		if (loadingMsg) loadingMsg();
		message.error('Failed to modify knowledge: ' + (error instanceof Error ? error.message : 'Unknown error'));
	}
}

const handleConfirmDelete = async (user_inst: string) => {
	if (!selectedNode.value) {
		message.warning('Please select a subquery node first.');
		return;
	}

	let loadingMsg: (() => void) | null = null;
	try {
		loadingMsg = message.loading('Deleting knowledge...', 0);
		const annotationIndices = selectedAnnotations.value.map(key => {
			const parts = key.split('-');
			return parseInt(parts[parts.length - 1]);
		});

		// 通过 store 获取 subquery 结构与下游 subqueries、full_sql
		console.log("Deleting knowledge at node:", selectedNode.value, "with annotations:", annotationIndices);


		const refined_sql = await sqlStore.fetchDeletedKnowledge(
			user_inst,
			selectedNode.value,
			annotationIndices
		);
		loadingMsg();

		if (refined_sql) {
			let genAnnoLoading: (() => void) | null = null;
			try {
				genAnnoLoading = message.loading('Regenerating Graph with deleted knowledge...', 0);
				const currentHistoryItem = sqlStore.history[sqlStore.currentHistoryIndex];
				const retrieve_res = currentHistoryItem?.retrieve_res || [];
				const keywords = currentHistoryItem?.keywords || [];
				const result = await CerebraAPI.genAnno(user_inst, retrieve_res, refined_sql);
				genAnnoLoading();
				await sqlStore.fetchSQLResult(user_inst, retrieve_res, refined_sql, result, keywords);
				message.success('SQL regenerated successfully after deletion!');
				window.dispatchEvent(new CustomEvent('exitModifyMode'));
			} catch (error) {
				if (genAnnoLoading) genAnnoLoading();
				message.error('Failed to regenerate SQL: ' + (error instanceof Error ? error.message : 'Unknown error'));
			}
		}
	} catch (error) {
		if (loadingMsg) loadingMsg();
		message.error('Failed to delete knowledge: ' + (error instanceof Error ? error.message : 'Unknown error'));
	}
}

const handleConfirmAdd = async (user_inst: string) => {
	let loadingMsg: (() => void) | null = null;
	try {
		loadingMsg = message.loading('Adding knowledge...', 0);
		const annotationIndices = selectedAnnotations.value.map(key => {
			const parts = key.split('-');
			return parseInt(parts[parts.length - 1]);
		});

		// 通过 store 获取 subquery 结构与下游 subqueries、full_sql
		const refined_sql = await sqlStore.fetchAddedKnowledge(
			user_inst,
			selectedNode.value,
			annotationIndices
		);
		loadingMsg();

		if (refined_sql) {
			let genAnnoLoading: (() => void) | null = null;
			try {
				genAnnoLoading = message.loading('Regenerating Graph with added knowledge...', 0);
				const currentHistoryItem = sqlStore.history[sqlStore.currentHistoryIndex];
				const retrieve_res = currentHistoryItem?.retrieve_res || [];
				const keywords = currentHistoryItem?.keywords || [];
				const result = await CerebraAPI.genAnno(user_inst, retrieve_res, refined_sql);
				genAnnoLoading();
				await sqlStore.fetchSQLResult(user_inst, retrieve_res, refined_sql, result, keywords);
				message.success('SQL regenerated successfully with added knowledge!');
				window.dispatchEvent(new CustomEvent('exitModifyMode'));
			} catch (error) {
				if (genAnnoLoading) genAnnoLoading();
				message.error('Failed to regenerate SQL: ' + (error instanceof Error ? error.message : 'Unknown error'));
			}
		}
	} catch (error) {
		if (loadingMsg) loadingMsg();
		message.error('Failed to add knowledge: ' + (error instanceof Error ? error.message : 'Unknown error'));
	}
}

const handleConfirm = async () => {
  const user_inst = inputValue.value;
  if (!user_inst.trim()) {
    message.warning('Please enter a query.');
    return;
  }

  if (currentMode.value === 'modify') {
    handleConfirmModify(user_inst);
		return;
  } else if (currentMode.value === 'delete') {
    handleConfirmDelete(user_inst);
    return;
  } else if (currentMode.value === 'add') {
    handleConfirmAdd(user_inst);
    return;
  }

  let keywordLoading: (() => void) | null = null;
  let retrieveLoading: (() => void) | null = null;
  let genSQLLoading: (() => void) | null = null;
  let genAnnoLoading: (() => void) | null = null;

  try {
    keywordLoading = message.loading("Extracting Keywords from Instructions (0%)...", 0);
    const keywords: string[] = await CerebraAPI.extNLKeyword(user_inst);
    keywordLoading();

    retrieveLoading = message.loading("Retrieving Code Snippets (25%) ...", 0);
    const retrieve_res: FRQueryLLMResp[] = await CerebraAPI.retrieveByNLKeyword(user_inst, keywords);
    retrieveLoading();

    genSQLLoading = message.loading("Generating SQL (50%) ...", 0);
    const resp_sql: string = await CerebraAPI.ragSQL(user_inst, retrieve_res);
    genSQLLoading();

    genAnnoLoading = message.loading("Linking Code and Knowledge (75%) ...", 0);
    const result = await CerebraAPI.genAnno(user_inst, retrieve_res, resp_sql);
    genAnnoLoading();
    message.success("Success! (100%)");

    await sqlStore.fetchSQLResult(user_inst, retrieve_res, resp_sql, result, keywords);
  } catch (error) {
    // 确保所有 loading 消息都被关闭
    if (keywordLoading) keywordLoading();
    if (retrieveLoading) retrieveLoading();
    if (genSQLLoading) genSQLLoading();
    if (genAnnoLoading) genAnnoLoading();

    message.error('Failed to process query: ' + (error instanceof Error ? error.message : 'Unknown error'));
  }
};

onMounted(() => {
  // 组件挂载后自动调整textarea高度
  handleInput();

  // 监听历史记录变化事件
  window.addEventListener('historyChanged', async (event: Event) => {
    const customEvent = event as CustomEvent<{nl_query: string}>;
    const { nl_query } = customEvent.detail;
    inputValue.value = nl_query;
    // 等待DOM更新完成后再调整textarea高度
    await nextTick();
    handleInput();
  });

  // 监听 KnowledgeView 的模式/选择变化
  window.addEventListener('knowledgeModeChanged', (event: Event) => {
    const customEvent = event as CustomEvent<{ mode: KnowledgeMode; selectedNode: string | null; selectedAnnotations: string[] }>;
    // 先保存当前模式的输入与选择
    saveCurrentToHistory();
    // 切换模式并恢复历史
    const h = getHistory(currentMode.value);
    h.selectedNode = customEvent.detail.selectedNode;
    h.selectedAnnotations = [...customEvent.detail.selectedAnnotations];
    restoreFromHistory(currentMode.value);
    currentMode.value = customEvent.detail.mode;
  });
});
</script>

<template>
  <div class="input-section">
    <div class="input-container">
      <textarea
        ref="textareaRef"
        v-model="inputValue"
        @input="handleInput"
        placeholder="Please enter your query..."
        class="input-textarea"
        rows="1"
      />
      <button @click="handleConfirm" class="confirm-btn">
        <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
          <path d="M5 12h14M12 5l7 7-7 7"/>
        </svg>
      </button>
    </div>
  </div>
</template>

<style scoped>
.input-section {
  width: 100%;
  margin-bottom: 10px;
}

.input-container {
  display: flex;
  align-items: flex-start;
  gap: 0;
  width: 100%;
  background-color: var(--common-background);
  padding: 8px 12px;
  min-height: 40px;
  position: relative;
}

.input-textarea {
  flex: 1;
  min-height: 24px;
  max-height: 140px;
  padding: 0;
  margin: 0;
  border: none;
  resize: none;
  font-family: var(--common-font-family);
  font-size: 20px;
  line-height: 1.4;
  outline: none;
  background: transparent;
  overflow-y: auto;
  box-shadow: none;
  -webkit-appearance: none;
  -moz-appearance: none;
  appearance: none;
}

.input-textarea:focus {
  border: none;
  box-shadow: none;
}

.confirm-btn {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 24px;
  height: 24px;
  border: none;
  background: transparent;
  color: #666;
  cursor: pointer;
  transition: color 0.2s;
  flex-shrink: 0;
  padding: 0;
  margin: 0;
  position: absolute;
  bottom: 8px;
  right: 28px;
}

.confirm-btn:hover {
  color: #333;
}
</style>
