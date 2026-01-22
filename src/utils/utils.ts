// Icon mapping
import relationIcon from '@/assets/relation-icon.svg'
import calculationIcon from '@/assets/calculation-icon.svg'
import outputIcon from '@/assets/output-icon.svg'
import conditionIcon from '@/assets/condition-icon.svg'
import dimensionIcon from '@/assets/dimension-icon.svg'
import defaultIcon from '@/assets/default-icon.svg'
import _ from 'lodash'

// Type icon mapping
export const typeIcons = {
  relation: relationIcon,
  calculation: calculationIcon,
  output: outputIcon,
  condition: conditionIcon,
  dimension: dimensionIcon,
  default: defaultIcon
}

// Color mapping
export const highlightColors = {
  dimension: '#decbe4',
  relation: '#d7ebff',
  calculation: '#fff0cc',
  output: '#ffd7d7',
  condition: '#caf1d9',
  default: '#ffd7d7',
} as const

export const MAIN_QUERY = "main query"

// Type definitions
export type IconType = keyof typeof typeIcons
export type ColorType = keyof typeof highlightColors

// Utility functions
export const getTypeIcon = (type: string) => {
  return typeIcons[type as IconType] || typeIcons.default
}

export const getTypeColor = (type: string) => {
  return highlightColors[type as ColorType] || highlightColors.default
}

// Convert 2D array to object array for DataView component
export const convertTableDataToObjects = (tableData: TableSampleValue): Record<string, string | number | null>[] => {
  if (!tableData.samples.length || !tableData.columns.length) {
    return []
  }

  return tableData.samples.map((row: (string | number | null)[]) => {
    const obj: Record<string, string | number | null> = {}
    tableData.columns.forEach((col: string, index: number) => {
      obj[col] = row[index] ?? null
    })
    return obj
  })
}

// Generic mapping function from intermediate result to TableSampleValue
export const mapIntermediateResultToTableSample = (res: InterSubqueryRes, tableName: string): TableSampleValue => {
  return {
    table_name: tableName,
    num_rows: res.dst_table_samp.length,
    column_types: res.dst_table_col_type,
    columns: res.dst_table_col,
    samples: res.dst_table_samp
  }
}

export const mapIntermediateResultToTableSample_anno = (res: { dst_table_col: string[], dst_table_samp: (string | number | null)[][], limit_rows?: number }, tableName: string): TableSampleValue => {
  return {
    table_name: tableName,
    num_rows: res.dst_table_samp.length,
    column_types: new Array(res.dst_table_col.length).fill('unknown'),
    columns: res.dst_table_col,
    samples: res.dst_table_samp,
    limit_rows: res.limit_rows
  }
}

// Get table data corresponding to annotation
export const getAnnotationTableData = (annotation: SQLAnnotation): TableSampleValue | null => {
  if (!annotation.intermediate_result) return null

  const result = annotation.intermediate_result

  const extractTableData = (res: { dst_table_col: string[], dst_table_samp: (string | number | null)[][], limit_rows?: number }) => {
    if (res && res.dst_table_col && res.dst_table_samp) {
        // Add annotation's limit_rows information to res
      const resWithLimitRows = {
        ...res,
        limit_rows: (annotation as SQLAnnotation).limit_rows || res.limit_rows
      }
      return mapIntermediateResultToTableSample_anno(resWithLimitRows, annotation.concept.name)
    }
    return null
  }

  // Extract corresponding results based on query type
  const typeResultMap = {
    relation: result.relation_res,
    calculation: result.calculation_res,
    condition: result.condition_res,
    dimension: result.dimension_res,
    output: result.output_res
  }

  const targetResult = typeResultMap[result.query_type as keyof typeof typeResultMap]
  return targetResult ? extractTableData(targetResult) : null
}

// Transform annotations, merge adjacent order+limit output into one
export const transformAnnotationsForMerging = (annotations: SQLAnnotation[]): SQLAnnotation[] => {
  if (annotations.length < 2) return annotations
  
  const result: SQLAnnotation[] = []
  let i = 0
  
  while (i < annotations.length) {
    const current = annotations[i]
    const next = annotations[i + 1]
    
    // Check if should merge: same subquery, adjacent, both output type, first is order, second is limit
    if (
      i < annotations.length - 1 &&
      current.subquery_name === next.subquery_name &&
      current.concept.type === 'output' &&
      next.concept.type === 'output' &&
      current.clause === 'order' &&
      next.clause === 'limit'
    ) {
      // Create merged annotation using order annotation as base
      const mergedAnnotation: SQLAnnotation = {
        ...current,
        clause: "order_limit",
        concept: {
          ...current.concept,
          name: `${current.concept.name} + ${next.concept.name}`,
          description: `${current.concept.description}`
        },
        debug_sql: [...current.debug_sql],
        // Merge positions information, including order and limit position ranges
        positions: current.positions && next.positions ? {
          start: current.positions.start,
          end: next.positions.end  // Use limit's end position
        } : current.positions,
        // Merge intermediate_result, add limit_rows information based on order
        limit_rows: (() => {
          // Extract limit count from next annotation's debug_sql
          const limitSql = next.sql_substring
          const limitMatch = limitSql.match(/LIMIT\s+(\d+)/i)
          return limitMatch ? parseInt(limitMatch[1]) : 0
        })()
      }

      result.push(mergedAnnotation)
      i += 2 // Skip next annotation
    } else {
      result.push(current)
      i++
    }
  }
  
  return result
}


export const getDisplayedClause = (clause: ClauseTypeT): string => {
  return clause === "select_exps" ? "Select" : 
          clause === "from_joins" ? "From, Join" :
          clause === "order_limit" ? "Order, Limit" :
          _.capitalize(clause);
}