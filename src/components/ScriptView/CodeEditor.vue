<script setup lang="ts">
import { ref, onMounted, onBeforeUnmount, nextTick, watch } from 'vue';
import * as monaco from 'monaco-editor';
import { highlightColors } from '../../utils/utils'
import { eventBus } from '../../utils/eventBus'
import EditorWorker from 'monaco-editor/esm/vs/editor/editor.worker?worker';

// Monaco Editor a global environment
self.MonacoEnvironment = {
  getWorker: function () {
    return new EditorWorker();
  },
};

// 定义 props
interface Props {
  sql?: string;
  annotations?: SQLAnnotation[];
  type?: string;
  subqueryName?: string; // 添加子查询名称prop
}

const props = withDefaults(defineProps<Props>(), {
  sql: '',
  annotations: () => [],
  type: 'default',
  subqueryName: ''
});

const editorContainer = ref<HTMLElement | null>(null);
let editor: monaco.editor.IStandaloneCodeEditor | null = null;
let decorations: string[] = [];

const THEME_NAME = 'custom-sql-theme';

// 组件内部状态
const currentSQL = ref<string>('');
const currentAnnotations = ref<SQLAnnotation[]>([]);
// 选择性高亮状态
const selectedAnnotationForHighlight = ref<{ subqueryName: string; index: number } | null>(null);

// 1. 定义 Monaco Editor 自定义主题
const defineCustomTheme = () => {
  const backgroundColor = props.type === 'subquery' ? '#ffffff' : '#f4f4f4'
  const lineHighlightColor = props.type === 'subquery' ? '#ffffff' : '#f4f4f4'
  const gutterColor = props.type === 'subquery' ? '#ffffff' : '#f4f4f4'

  monaco.editor.defineTheme(THEME_NAME, {
    base: 'vs',
    inherit: true,
    rules: [],
    colors: {
      'editor.background': backgroundColor,
      'editor.lineHighlightBackground': lineHighlightColor,
      'editorGutter.background': gutterColor,
      'focusBorder': '#f4f4f4',
    },
  });
};

// 2. 创建编辑器实例
const createEditor = () => {
  if (!editorContainer.value) return;

  defineCustomTheme();

  const options: monaco.editor.IStandaloneEditorConstructionOptions = {
    value: currentSQL.value,
    language: 'sql',
    theme: THEME_NAME,
    readOnly: false,
    minimap: { enabled: false },
    scrollBeyondLastLine: false,
    lineNumbers: props.type === 'subquery' ? 'off' : 'on',
    automaticLayout: true,
    wordWrap: 'on',
    fontSize: 14,
  };

  try {
    editor = monaco.editor.create(editorContainer.value, options);
  } catch (error) {
    console.error('Failed to create Monaco Editor:', error);
  }
};

// 3. 应用高亮
const applyHighlights = () => {
  if (!editor || !currentAnnotations.value.length) {
    return;
  }

  const model = editor.getModel();
  if (!model) return;

  const newDecorations: monaco.editor.IModelDeltaDecoration[] = [];

  for (let i = 0; i < currentAnnotations.value.length; i++) {
    const annotation = currentAnnotations.value[i];
    if (!annotation.positions) continue;

    const { start, end } = annotation.positions;
    if (typeof start !== 'number' || typeof end !== 'number') continue;

    let cssClass = 'sql-highlight-default';
    let description = '';

    // 检查是否有选择性高亮，且当前子查询匹配
    const shouldHighlight = !selectedAnnotationForHighlight.value || 
      (selectedAnnotationForHighlight.value.subqueryName === props.subqueryName && 
       selectedAnnotationForHighlight.value.index === i);

    if (shouldHighlight) {
      const conceptType = annotation.concept.type;
      cssClass = `sql-highlight-${conceptType}`;
      description = annotation.concept.description;
    } else {
      // 不高亮时使用透明类
      cssClass = 'sql-highlight-none';
      description = annotation.concept.description;
    }

    try {
      const startPos = model.getPositionAt(start);
      const endPos = model.getPositionAt(end + 1);

      newDecorations.push({
        range: new monaco.Range(startPos.lineNumber, startPos.column, endPos.lineNumber, endPos.column),
        options: {
          inlineClassName: cssClass,
          hoverMessage: { value: description },
          stickiness: monaco.editor.TrackedRangeStickiness.NeverGrowsWhenTypingAtEdges,
        },
      });
    } catch (error) {
      console.error('Failed to calculate highlight position:', error, { start, end });
    }
  }

  if (newDecorations.length > 0) {
    decorations = editor.deltaDecorations(decorations, newDecorations);
  }
};

// 更新编辑器内容和高亮
const updateEditorContent = (sql: string, annotations: SQLAnnotation[]) => {
  currentSQL.value = sql;
  currentAnnotations.value = annotations;

  if (editor) {
    // 设置 SQL 内容
    editor.setValue(sql);

    // 清除旧的高亮
    decorations = editor.deltaDecorations(decorations, []);

    // 等待下一个 tick 后应用高亮
    nextTick(() => {
      applyHighlights();
    });
  } else {
    console.log('Editor not ready yet');
  }
};

// 监听 props 变化
watch(() => props.sql, (newSql) => {
  if (newSql !== currentSQL.value) {
    updateEditorContent(newSql, props.annotations);
  }
});

watch(() => props.annotations, (newAnnotations) => {
  if (JSON.stringify(newAnnotations) !== JSON.stringify(currentAnnotations.value)) {
    updateEditorContent(props.sql, newAnnotations);
  }
}, { deep: true });

// 处理选择性高亮事件
const handleAnnotationHighlight = (data: EventData) => {
  if (data === null) {
    // 清除选择性高亮
    selectedAnnotationForHighlight.value = null;
  } else if (typeof data === 'object' && 'subqueryName' in data && 'index' in data) {
    const eventSubqueryName = data.subqueryName as string;
    
    // 检测选中的subqueryName是否与当前CodeEditor的subqueryName一致
    if (eventSubqueryName === props.subqueryName) {
      // 设置选择性高亮
      selectedAnnotationForHighlight.value = {
        subqueryName: eventSubqueryName,
        index: data.index as number
      };
    } else {
      // 不一样的情况就清除选择性高亮
      selectedAnnotationForHighlight.value = null;
    }
  }
  
  // 重新应用高亮
  nextTick(() => {
    applyHighlights();
  });
};

// 组件挂载时创建编辑器
onMounted(() => {
  createEditor();

  // 检查是否已经有数据需要处理
  if (props.sql || props.annotations.length > 0) {
    updateEditorContent(props.sql, props.annotations);
  }

  // 监听选择性高亮事件
  eventBus.on('annotation_highlight', handleAnnotationHighlight);
});

// 组件卸载时销毁编辑器
onBeforeUnmount(() => {
  if (editor) {
    editor.dispose();
    editor = null;
  }
  
  // 清理事件监听器
  eventBus.off('annotation_highlight', handleAnnotationHighlight);
});
</script>

<template>
  <div class="code-editor">
    <div ref="editorContainer" class="monaco-editor-container"></div>
  </div>
</template>

<style scoped>
.code-editor {
  width: 100%;
  height: 100%;
  display: flex;
  flex-direction: column;
}

.monaco-editor-container {
  flex: 1;
  overflow: hidden;
  min-height: 100%; /* 确保有足够的高度显示内容 */
}

/* 使用 :deep() 来应用 Monaco Editor 的样式 */
.monaco-editor-container :deep(.sql-highlight-dimension) {
  background-color: v-bind('highlightColors.dimension');
}
.monaco-editor-container :deep(.sql-highlight-relation) {
  background-color: v-bind('highlightColors.relation');
}
.monaco-editor-container :deep(.sql-highlight-calculation) {
  background-color: v-bind('highlightColors.calculation');
}
.monaco-editor-container :deep(.sql-highlight-output) {
  background-color: v-bind('highlightColors.output');
}
.monaco-editor-container :deep(.sql-highlight-condition) {
  background-color: v-bind('highlightColors.condition');
}
.monaco-editor-container :deep(.sql-highlight-default) {
  background-color: v-bind('highlightColors.default');
}
.monaco-editor-container :deep(.sql-highlight-none) {
  background-color: transparent;
}
</style>
