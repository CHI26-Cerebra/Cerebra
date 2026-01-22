/**
 * @fileoverview Defines the core TypeScript types for the application,
 */

/**
 * Represents a concept that can be part of a query or top-level concept.
 * @property {string} name - Name of the concept
 * @property {boolean} is_reuse - Indicates whether this concept is reused
 * @property {string} type - Type of the concept (e.g., 'schemas', 'output', 'condition')
 * @property {string} description - Detailed description of the concept
 */
interface Concept {
  name: string
  is_reuse: boolean
  type: string
  description: string
}

type ClauseTypeT = "select_exps" | "distinct" | "from_joins" | "where" | "group" | "having" | "order" | "limit" | "order_limit";

type CerebraDataTypeT = 'categorical' | 'numerical' | 'unknown';

/**
 * Backend returned annotation style. Why is there another one below? Because clause conversion is written in frontend
 */

interface SQLAnnotation {
  sql_substring: string;
  debug_sql: string[];
  concept: Concept;
  positions: {
    start: number;
    end: number;
  } | null;
  clause: ClauseTypeT;
  subquery_name: string;
  subquery_sql: string;
  intermediate_result: IntermediateQueryRes | null;
  limit_rows?: number; // For merged order+limit, marks the number of limit rows
}

interface FRQueryLLMResp {
  filename: string;
  use_all: boolean;
  indices: number[];
}

/**
 * A node in the structured knowledge tree.
 * @property {string} name - Name of the node (e.g., 'IsolatedElements', 'SELECT')
 * @property {string} sql - SQL block corresponding to this node
 * @property {SQLAnnotation[]} annotations - Array of annotations directly belonging to this node
 */
interface StructuredNode {
  name: string
  sql: string
  annotations: SQLAnnotation[]
}

/**
 * API返回的SQL结果的根对象。
 * @property {string} sql_script - 完整的SQL脚本
 * @property {SQLAnnotation[]} annotations - SQL脚本的扁平化注解列表
 * @property {FlowChart} [flow_chart] - SQL脚本的流程图表示
 */
interface SQLResult {
  sql_script: string
  annotations: SQLAnnotation[]
  flow_chart: FlowChart
}

/**
 * 数据库信息
 * @property {string} name - 数据库名称
 * @property {string} db_folder - 数据库所在文件夹
 * @property {string} db_filepath - 数据库文件路径
 */
interface DBInfo {
  name: string;
  db_folder: string;
  db_filepath: string;
}

/**
 * 列的描述
 * @property {string} column_name - 列名
 * @property {string} column_description - 列的描述
 * @property {string | null} value_description - 列中值的描述
 */
interface ColumnDescription {
    column_name: string;
    column_description: string;
    value_description: string | null;
}

/**
 * 表的样本值
 * @property {string} table_name - 表名
 * @property {number} num_rows - 行数
 * @property {CerebraDataTypeT[]} column_types - 列类型
 * @property {string[]} columns - 列名数组
 * @property {(string | number | null)[][]} samples - 样本数据
 * @property {number} [limit_rows] - 可选，用于合并后的order+limit，标记limit的行数
 */
interface TableSampleValue {
    table_name: string;
    num_rows: number;
    column_types: CerebraDataTypeT[];
    columns: string[];
    samples: (string | number | null)[][];
    limit_rows?: number;
}

/**
 * 数据字典
 * @property {{ [tableName: string]: ColumnDescription[] }} description - 表的描述
 * @property {TableSampleValue[]} sample - 表的样本值
 */
interface DataDict {
    description: { [tableName: string]: ColumnDescription[] };
    sample: TableSampleValue[];
}

/**
 * FlowChart节点
 * @property {string} name - 节点名称
 * @property {string} sql - SQL语句
 * @property {string} type - 节点类型 ('knowledge' | 'subquery' | 'table')
 * @property {SQLAnnotation[]} [annotations] - 节点的注解数组
 * @property {TableSampleValue} [table_info] - 表节点的表信息
 * @property {number} [x] - 节点x坐标
 * @property {number} [y] - 节点y坐标
 */
interface FlowChartNode {
  name: string
  sql: string
  type: 'knowledge' | 'subquery' | 'table'
  annotations: SQLAnnotation[] | undefined
  table_info: TableSampleValue | undefined
  x?: number
  y?: number
}

/**
 * FlowChart边
 * @property {string} from - 起始节点名称
 * @property {string} to - 目标节点名称
 * @property {string} type - 边类型 ('arrow' | 'line')
 * @property {Array<{x: number, y: number}>} [points] - 边的路径点
 */
interface FlowChartEdge {
  from: string
  to: string
  type: 'arrow' | 'line'
  points?: Array<{x: number, y: number}>
  path?: string
  isDragging?: boolean
}

/**
 * FlowChart数据结构
 * @property {FlowChartNode[]} nodes - 节点数组
 * @property {FlowChartEdge[]} edges - 边数组
 */
interface FlowChart {
  nodes: FlowChartNode[]
  edges: FlowChartEdge[]
}

interface highlightAnnotation {
  subqueryName: string;
  index: number;
}

/**
 * 事件数据类型联合
 */
type EventData = TableSampleValue | string | highlightAnnotation | null

/**
 * 中间结果相关的类型定义
 */
interface InterCalRes {
  dst_table_samp: (string | number | null)[][]
  dst_table_col: string[]
}

interface InterConRes {
  dst_table_samp: (string | number | null)[][]
  dst_table_col: string[]
  num_rows_no_cond: number
  num_rows_one_cond: number
  num_rows_all_cond: number
}

interface InterRelRes {
  dst_table_samp: (string | number | null)[][]
  dst_table_col: string[]
  num_rows: number
}

interface InterDimRes {
  dst_table_samp: (string | number | null)[][]
  dst_table_col: string[]
}

interface InterOutRes {
  dst_table_samp: (string | number | null)[][]
  dst_table_col: string[]
  num_rows: number
  dst_table_samp_wo: (string | number | null)[][]
  dst_table_col_wo: string[]
  num_rows_wo: number
  limit_rows?: number // 用于合并后的order+limit，标记limit的行数
}

interface InterSubqueryRes {
  dst_table_samp: (string | number | null)[][]
  dst_table_col: string[]
  dst_table_col_type: List[CerebraDataTypeT]
}

interface IntermediateQueryRes {
  query_type: "subquery" | "relation" | "calculation" | "condition" | "dimension" | "output"
  calculation_res: InterCalRes | null
  condition_res: InterConRes | null
  relation_res: InterRelRes | null
  dimension_res: InterDimRes | null
  output_res: InterOutRes | null
  subquery_res: InterSubqueryRes | null
}

/**
 * 历史记录项
 * @property {string} id - 唯一标识符
 * @property {string} nl_query - 用户的自然语言查询
 * @property {string[]} keywords - 提取的关键词
 * @property {FRQueryLLMResp[]} retrieve_res - 检索结果
 * @property {string} resp_sql - 生成的SQL
 * @property {SQLResult} sqlResult - SQL执行结果
 * @property {Date} timestamp - 创建时间
 */
interface HistoryItem {
  id: string
  nl_query: string
  keywords: string[]
  retrieve_res: FRQueryLLMResp[]
  resp_sql: string
  sqlResult: SQLResult
  timestamp: Date
}

/**
 * 修改模式状态
 */
interface ModifyModeState {
  isModifyMode: boolean
  selectedNode: string | null
  selectedAnnotations: string[]
}

type KnowledgeMode = 'view' | 'modify' | 'delete' | 'add'
