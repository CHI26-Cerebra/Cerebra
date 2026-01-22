import { ref } from 'vue'
import { defineStore } from 'pinia'
import { CerebraAPI } from '@/api/httpClient'
import { mapIntermediateResultToTableSample, transformAnnotationsForMerging } from '../utils/utils'

export const useSQLStore = defineStore('sql', () => {
  const sqlResult = ref<SQLResult | null>(null)
  const error = ref<string | null>(null)

  // 历史记录相关状态
  const history = ref<HistoryItem[]>([])
  const currentHistoryIndex = ref<number>(-1)

  const fetchSQLResult = async (nl_query: string, retrieve_res: FRQueryLLMResp[], resp_sql: string, result: SQLResult, keywords: string[] = []) => {
    error.value = null
    try {
      // 对annotations进行合并处理
      const transformedResult = {
        ...result,
        annotations: transformAnnotationsForMerging(result.annotations)
      }

      // 对flow_chart中的annotations也进行合并处理
      if (transformedResult.flow_chart && transformedResult.flow_chart.nodes) {
        transformedResult.flow_chart.nodes = transformedResult.flow_chart.nodes.map(node => {
          if (node.annotations) {
            return {
              ...node,
              annotations: transformAnnotationsForMerging(node.annotations)
            }
          }
          return node
        })
      }

      sqlResult.value = transformedResult
      result = transformedResult

      // 自动获取所有subquery节点的中间结果
      if (result.flow_chart && result.flow_chart.nodes) {
        await fetchAllSubqueryIntermediateResults(result.flow_chart.nodes)
      }

      // 自动获取所有annotation的中间结果
      if (result.annotations && result.annotations.length > 0) {
        await fetchAllIntermediateResults(result.annotations)
      }
      console.log("fetchSQLResult, nl_query:", nl_query, "\nkeywords:", keywords, "\nretrieve_res:", retrieve_res, "\nresp_sql:", resp_sql, "\nresult:", result)
      // 添加到历史记录
      addToHistory(nl_query, keywords, retrieve_res, resp_sql, result)
    } catch (err) {
      error.value = err instanceof Error ? err.message : '未知错误'
    }
  }

  // 添加到历史记录
  const addToHistory = (nl_query: string, keywords: string[], retrieve_res: FRQueryLLMResp[], resp_sql: string, result: SQLResult) => {
    const historyItem: HistoryItem = {
      id: Date.now().toString(),
      nl_query,
      keywords,
      retrieve_res,
      resp_sql,
      sqlResult: result,
      timestamp: new Date()
    }

    // 如果当前不在历史记录末尾，删除当前位置之后的所有记录
    if (currentHistoryIndex.value < history.value.length - 1) {
      history.value = history.value.slice(0, currentHistoryIndex.value + 1)
    }

    history.value.push(historyItem)
    currentHistoryIndex.value = history.value.length - 1
  }

  // 回退到上一个历史记录
  const goBack = () => {
    if (currentHistoryIndex.value > 0) {
      currentHistoryIndex.value--
      const item = history.value[currentHistoryIndex.value]
      sqlResult.value = item.sqlResult
      // 触发事件通知其他组件更新输入框内容
      window.dispatchEvent(new CustomEvent('historyChanged', { detail: { nl_query: item.nl_query } }))
    }
  }

  // 前进到下一个历史记录
  const goForward = () => {
    if (currentHistoryIndex.value < history.value.length - 1) {
      currentHistoryIndex.value++
      const item = history.value[currentHistoryIndex.value]
      sqlResult.value = item.sqlResult
      // 触发事件通知其他组件更新输入框内容
      window.dispatchEvent(new CustomEvent('historyChanged', { detail: { nl_query: item.nl_query } }))
    }
  }

  // 检查是否可以回退
  const canGoBack = () => currentHistoryIndex.value > 0

  // 检查是否可以前进
  const canGoForward = () => currentHistoryIndex.value < history.value.length - 1

  // 获取所有annotation的中间结果
  const fetchAllIntermediateResults = async (annotations: SQLAnnotation[]) => {
    if (!sqlResult.value) return

    const promises = annotations.map(async (annotation, index) => {
      if (annotation.debug_sql && annotation.debug_sql.length > 0) {
        try {
          const result = await CerebraAPI.fetchIntermediateRes(
            annotation.concept.type,
            annotation.debug_sql
          )

          // 将中间结果保存到annotation中
          if (!sqlResult.value!.annotations[index].intermediate_result) {
            sqlResult.value!.annotations[index].intermediate_result = result
          }
        } catch (error) {
          console.error(`Failed to fetch intermediate result for annotation ${annotation}:`, error)
        }
      }
    })

    await Promise.all(promises)
  }

  // 获取所有subquery节点的中间结果
  const fetchAllSubqueryIntermediateResults = async (nodes: FlowChartNode[]) => {
    if (!sqlResult.value) return

    const subqueryNodes = nodes.filter(node => node.type === 'subquery')

    const promises = subqueryNodes.map(async (node) => {
      try {
        // 为subquery节点创建完整的SQL（包含原始SQL和节点SQL）
        const fullSql = sqlResult.value!.sql_script
        const nodeSql = node.sql

        const result = await CerebraAPI.fetchIntermediateRes(
          'subquery',
          [nodeSql, fullSql]
        )

        // 将中间结果保存到节点的table_info中
        if (result && result.subquery_res) {
          // 找到对应的节点索引，然后更新整个节点对象以触发响应式更新
          const nodeIndex = sqlResult.value!.flow_chart.nodes.findIndex(n => n.name === node.name)
          if (nodeIndex !== -1) {
            // 创建新的节点对象以触发响应式更新
            const tInfo = mapIntermediateResultToTableSample(result.subquery_res, node.name);
            const updatedNode = {
              ...sqlResult.value!.flow_chart.nodes[nodeIndex],
              table_info: tInfo
            }
            sqlResult.value!.flow_chart.nodes[nodeIndex] = updatedNode
          }
        }
      } catch (error) {
        console.error(`Failed to fetch intermediate result for subquery node ${node.name}:`, error)
      }
    })

    await Promise.all(promises)
  }

  // 获取单个annotation的中间结果
  const fetchIntermediateResult = async (annotation: SQLAnnotation, index: number) => {
    if (!sqlResult.value || !annotation.debug_sql || annotation.debug_sql.length === 0) {
      return
    }

    // 如果已经有结果，直接返回
    if (annotation.intermediate_result) {
      return annotation.intermediate_result
    }

    try {
      const result = await CerebraAPI.fetchIntermediateRes(
        annotation.concept.type,
        annotation.debug_sql
      )

      // 保存结果到sqlResult中
      if (sqlResult.value.annotations[index]) {
        sqlResult.value.annotations[index].intermediate_result = result
      }

      return result
    } catch (error) {
      console.error('Failed to fetch intermediate result:', error)
      return null
    }
  }

  const calDownstreamNode = (node_name: string): StructuredNode[] => {
		if (!sqlResult.value) {
      console.warn("[calDownstreamNode] No edges or nodes found");
      return []
    }

		const edges = sqlResult.value.flow_chart.edges
		const nodes = sqlResult.value.flow_chart.nodes

    const visited = new Set<string>()
    const downstreamNodes: string[] = []

    // 深度优先搜索找出所有下游节点
    const dfs = (currentNode: string) => {
      if (visited.has(currentNode)) {
        return
      }
      visited.add(currentNode)

      // 找出从当前节点出发的所有边
      const outgoingEdges = edges.filter(edge => edge.from === currentNode)

      for (const edge of outgoingEdges) {
        const targetNode = edge.to
        if (!downstreamNodes.includes(targetNode)) {
          downstreamNodes.push(targetNode)
        }
        // 递归查找目标节点的下游节点
        dfs(targetNode)
      }
    }
    dfs(node_name)

		// Only keep subquery type node. And do not include anonymous node.
		const collected: StructuredNode[] = [];
		downstreamNodes.forEach(node => {
			const nodeInfo = nodes.find(n => n.name === node)
			if (nodeInfo && nodeInfo.type === 'subquery' && !nodeInfo.name.startsWith("subquery_")) {
				collected.push({
					sql: nodeInfo.sql,
					name: nodeInfo.name,
					annotations: nodeInfo.annotations!
				})
			}
		})
		return collected
	}

	const fetchModifiedKnowledge = async (user_inst: string, subquery_name: string, anno_indices: number[]): Promise<string> => {
    // If anno_indices is empty list, that means the user only points out the subquery node
		if (!sqlResult.value) {
			console.warn("[fetchModifiedKnowledge] No SQL result found");
			return ""
		}
		const nodes = sqlResult.value.flow_chart.nodes;
		const tar_node = nodes.find(n => n.name === subquery_name);
		if (!tar_node) {
			throw new Error(`Node ${subquery_name} not found in flow chart`);
		}
    const _tar_node_annos = tar_node.annotations;
    if (!_tar_node_annos) {
      throw new Error(`Node ${subquery_name} has no "annotations" attribute`);
    }

    const tar_annos = anno_indices.map(idx => _tar_node_annos[idx])
		const tar_sub: StructuredNode = {
			sql: tar_node.sql,
			name: tar_node.name,
			annotations: tar_annos
		}
		const ds_nodes: StructuredNode[] = calDownstreamNode(subquery_name);
		const refined_sql: string = await CerebraAPI.modifyKnowledge(tar_sub, ds_nodes, sqlResult.value.sql_script, user_inst)
		return refined_sql
	}

  const fetchDeletedKnowledge = async (user_inst: string, subquery_name: string, anno_indices: number[]): Promise<string> => {
    if (!sqlResult.value) {
      console.warn("[fetchDeletedKnowledge] No SQL result found");
      return ""
    }
    const nodes = sqlResult.value.flow_chart.nodes;
		const tar_node = nodes.find(n => n.name === subquery_name);
		if (!tar_node) {
			throw new Error(`Node ${subquery_name} not found in flow chart`);
		}
    const _tar_node_annos = tar_node.annotations;
    if (!_tar_node_annos) {
      throw new Error(`Node ${subquery_name} has no "annotations" attribute`);
    }
    const tar_annos = anno_indices.map(idx => _tar_node_annos[idx])
		const tar_sub: StructuredNode = {
			sql: tar_node.sql,
			name: tar_node.name,
			annotations: tar_annos
		}
		const ds_nodes: StructuredNode[] = calDownstreamNode(subquery_name);
    console.log("Before calling deleteKnowledge, target node:", tar_sub, "downstream nodes:", ds_nodes);

		const refined_sql: string = await CerebraAPI.deleteKnowledge(tar_sub, ds_nodes, sqlResult.value.sql_script, user_inst)
		return refined_sql
  }

  const fetchAddedKnowledge = async (user_inst: string, subquery_name: string | null, anno_indices: number[]): Promise<string> => {
    if (!sqlResult.value) {
      console.warn("[addKnowledge] No SQL result found");
      return ""
    }

    if (subquery_name === null) {
      // 添加新知识：不依赖现有节点，传递空的 StructuredNode
      const emptyNode: StructuredNode = {
        sql: "",
        name: "",
        annotations: []
      }
      const refined_sql: string = await CerebraAPI.addKnowledge(emptyNode, [], sqlResult.value.sql_script, user_inst)
      return refined_sql
    }

    // 在现有节点上添加知识
    const nodes = sqlResult.value.flow_chart.nodes;
		const tar_node = nodes.find(n => n.name === subquery_name);
		if (!tar_node) {
			throw new Error(`Node ${subquery_name} not found in flow chart`);
		}
    const _tar_node_annos = tar_node.annotations;
    if (!_tar_node_annos) {
      throw new Error(`Node ${subquery_name} has no "annotations" attribute`);
    }
    const tar_annos = anno_indices.map(idx => _tar_node_annos[idx])
		const tar_sub: StructuredNode = {
			sql: tar_node.sql,
			name: tar_node.name,
			annotations: tar_annos
		}
		const ds_nodes: StructuredNode[] = calDownstreamNode(subquery_name);
    const refined_sql: string = await CerebraAPI.addKnowledge(tar_sub, ds_nodes, sqlResult.value.sql_script, user_inst)
    return refined_sql
  }

  const clearResult = () => {
    sqlResult.value = null
    error.value = null
  }

  return {
    sqlResult,
    error,
    fetchSQLResult,
    fetchIntermediateResult,
		fetchModifiedKnowledge,
    fetchDeletedKnowledge,
    fetchAddedKnowledge,
    clearResult,
    history,
    currentHistoryIndex,
    goBack,
    goForward,
    canGoBack,
    canGoForward
  }
})
