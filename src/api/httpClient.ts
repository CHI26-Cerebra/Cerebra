export class CerebraAPI {
	// API 根路径
	static readonly BASE_URL = 'http://localhost:1022';


  static async listDB(): Promise<DBInfo[]> {
		try {
			const response = await fetch(`${this.BASE_URL}/list_db`, {
				method: 'POST',
				headers: {
					'Content-Type': 'application/json',
				},
				signal: AbortSignal.timeout(10000), // 10秒超时
			});

			if (!response.ok) {
				throw new Error(`HTTP Error! Status: ${response.status}`);
			}

			const data = await response.json();
			if (data.error) {
				throw new Error(data.error);
			}
			return data.databases as DBInfo[];
		} catch (error) {
			const errorMessage = error instanceof Error ? error.message : 'Unknown error';
			console.error('Failed to list databases:', errorMessage);
			throw new Error(`API call failed: ${errorMessage}`);
		}
	};

	static async chooseDB(db_name: string): Promise<void> {
		try {
			const response = await fetch(`${this.BASE_URL}/choose_db`, {
				method: 'POST',
				headers: {
					'Content-Type': 'application/json',
				},
				body: JSON.stringify({ db_name }),
				signal: AbortSignal.timeout(10000), // 10秒超时
			});

			if (!response.ok) {
				const errorData = await response.json().catch(() => ({ error: `HTTP Error! Status: ${response.status}` }));
				throw new Error(errorData.error || `HTTP Error! Status: ${response.status}`);
			}

			const data = await response.json();
			if (data.error) {
				throw new Error(data.error);
			}
		} catch (error) {
			const errorMessage = error instanceof Error ? error.message : 'Unknown error';
			console.error('Failed to choose database:', errorMessage);
			throw new Error(`API call failed: ${errorMessage}`);
		}
	};

	static async getDataDict(num_samples: number): Promise<DataDict> {
		try {
			const response = await fetch(`${this.BASE_URL}/get_data_dict`, {
				method: 'POST',
				headers: {
					'Content-Type': 'application/json',
				},
				body: JSON.stringify({ num_samples }),
				signal: AbortSignal.timeout(10000), // 10秒超时
			});

			if (!response.ok) {
				throw new Error(`HTTP Error! Status: ${response.status}`);
			}

			const data = await response.json();
			if (data.error) {
				throw new Error(data.error);
			}
			return {
				description: data.data_descrip,
				sample: data.data_sample,
			} as DataDict;
		} catch (error) {
			const errorMessage = error instanceof Error ? error.message : 'Unknown error';
			console.error('Failed to get data dictionary:', errorMessage);
			throw new Error(`API call failed: ${errorMessage}`);
		}
	};

	static async genSchemaExpTable(table_name: string): Promise<DataDict['description']> {
		try {
			const response = await fetch(`${this.BASE_URL}/gen_schema_exp_table`, {
				method: 'POST',
				headers: {
					'Content-Type': 'application/json',
				},
				body: JSON.stringify({ table_name }),
				signal: AbortSignal.timeout(30000), // 30秒超时
			});

			if (!response.ok) {
				const errorData = await response.json().catch(() => ({ error: `HTTP Error! Status: ${response.status}` }));
				throw new Error(errorData.error || `HTTP Error! Status: ${response.status}`);
			}

			const data = await response.json();
			if (data.error) {
				throw new Error(data.error);
			}
			return data.data_descrip as DataDict['description'];
		} catch (error) {
			const errorMessage = error instanceof Error ? error.message : 'Unknown error';
			console.error(`Failed to generate schema explanation for table ${table_name}:`, errorMessage);
			throw new Error(`API call failed: ${errorMessage}`);
		}
	};

	static async refineSchema(table_name: string, column_name: string, new_description: string): Promise<ColumnDescription | null> {
		try {
			const response = await fetch(`${this.BASE_URL}/refine_schema`, {
				method: 'POST',
				headers: {
					'Content-Type': 'application/json',
				},
				body: JSON.stringify({ table_name, col_name: column_name, partial_desc: new_description }),
				signal: AbortSignal.timeout(30000), // 30秒超时
			});

			if (!response.ok) {
				const errorData = await response.json().catch(() => ({ error: `HTTP Error! Status: ${response.status}` }));
				throw new Error(errorData.error || `HTTP Error! Status: ${response.status}`);
			}

			const data = await response.json();
			console.log(data);
			if (data.error) {
				throw new Error(data.error);
			}
			return data.refine_res as ColumnDescription | null;
		} catch (error) {
			const errorMessage = error instanceof Error ? error.message : 'Unknown error';
			console.error(`Failed to refine schema for column ${column_name} in table ${table_name}:`, errorMessage);
			throw new Error(`API call failed: ${errorMessage}`);
		}
	};

	static async extKnow(mode: 'i' | 'c'): Promise<void> {
		try {
			const response = await fetch(`${this.BASE_URL}/ext_know`, {
				method: 'POST',
				headers: {
					'Content-Type': 'application/json',
				},
				body: JSON.stringify({ mode }),
				// 由于这个请求时间可能很长且难以预测，设置较长的超时时间或不设置超时
				// signal: AbortSignal.timeout(300000), // 5分钟超时，可以根据需要调整
			});

			if (!response.ok) {
				const errorData = await response.json().catch(() => ({ error: `HTTP Error! Status: ${response.status}` }));
				throw new Error(errorData.error || `HTTP Error! Status: ${response.status}`);
			}

			const data = await response.json();
			if (data.error) {
				throw new Error(data.error);
			}
			// 成功完成，无需返回数据
		} catch (error) {
			const errorMessage = error instanceof Error ? error.message : 'Unknown error';
			console.error('Failed to extract knowledge:', errorMessage);
			throw new Error(`API call failed: ${errorMessage}`);
		}
	};

	static async encodeKnow(): Promise<void> {
		try {
			const response = await fetch(`${this.BASE_URL}/encode_know`, {
				method: 'POST',
				headers: {
					'Content-Type': 'application/json',
				},
				// 不设置超时
			});

			if (!response.ok) {
				const errorData = await response.json().catch(() => ({ error: `HTTP Error! Status: ${response.status}` }));
				throw new Error(errorData.error || `HTTP Error! Status: ${response.status}`);
			}

			const data = await response.json();
			if (data.error) {
				throw new Error(data.error);
			}
			// 成功完成，无需返回数据
		} catch (error) {
			const errorMessage = error instanceof Error ? error.message : 'Unknown error';
			console.error('Knowledge encoding failed:', errorMessage);
			throw new Error(`API call failed: ${errorMessage}`);
		}
	};

	static async fetchIntermediateRes(query_type: string, debug_sql: string[]): Promise<IntermediateQueryRes> {
		try {
			const response = await fetch(`${this.BASE_URL}/intermediate_res`, {
				method: 'POST',
				headers: {
					'Content-Type': 'application/json',
				},
				body: JSON.stringify({ query_type, debug_sql }),
				signal: AbortSignal.timeout(20000), // 20秒超时
			});

			if (!response.ok) {
				const errorData = await response.json().catch(() => ({ error: `HTTP Error! Status: ${response.status}` }));
				throw new Error(errorData.error || `HTTP Error! Status: ${response.status}`);
			}

			const data = await response.json();
			if (data.error) {
				throw new Error(data.error);
			}
			return data.intermediate_res;
		} catch (error) {
			const errorMessage = error instanceof Error ? error.message : 'Unknown error';
			console.error('Failed to fetch intermediate results:', errorMessage);
			throw new Error(`API call failed: ${errorMessage}`);
		}
	};

	static async extNLKeyword(nl_query: string): Promise<string[]> {
		try {
			const response = await fetch(`${this.BASE_URL}/ext_nl_keyword`, {
				method: 'POST',
				headers: {
					'Content-Type': 'application/json',
				},
				body: JSON.stringify({ nl_query }),
				signal: AbortSignal.timeout(20000), // 20秒超时
			});

			if (!response.ok) {
				throw new Error(`HTTP错误! 状态码: ${response.status}`);
			}
			const data = await response.json();
			if (data.error) {
				throw new Error(data.error);
			}

			return data.keywords as string[];
		} catch (error) {
			const errorMessage = error instanceof Error ? error.message : 'Unknown error';
			console.error('Failed to extract NL keywords:', errorMessage);
			throw new Error(`API call failed: ${errorMessage}`);
		}
	};

	static async retrieveByNLKeyword(nl_query: string, keywords: string[]): Promise<FRQueryLLMResp[]> {
		try {
			const response = await fetch(`${this.BASE_URL}/retrieve_by_nl_keyword`, {
				method: 'POST',
				headers: {
					'Content-Type': 'application/json',
				},
				body: JSON.stringify({ nl_query, keywords }),
				signal: AbortSignal.timeout(20000), // 20秒超时
			});

			if (!response.ok) {
				throw new Error(`HTTP错误! 状态码: ${response.status}`);
			}

			const data = await response.json();
			if (data.error) {
				throw new Error(data.error);
			}
			return data.results as FRQueryLLMResp[];
		} catch (error) {
			const errorMessage = error instanceof Error ? error.message : 'Unknown error';
			console.error('Failed to retrieve by NL keywords:', errorMessage);
			throw new Error(`API call failed: ${errorMessage}`);
		}
	};

	static async ragSQL(nl_query: string, retrieve_res: FRQueryLLMResp[]): Promise<string> {
		try {
			const response = await fetch(`${this.BASE_URL}/rag_sql`, {
				method: 'POST',
				headers: {
					'Content-Type': 'application/json',
				},
				body: JSON.stringify({ nl_query, retrieve_res }),
				signal: AbortSignal.timeout(20000), // 20秒超时
			});
			if (!response.ok) {
				throw new Error(`HTTP错误! 状态码: ${response.status}`);
			}
			const data = await response.json();
			if (data.error) {
				throw new Error(data.error);
			}
			return data.resp_sql as string;
		} catch (error) {
			const errorMessage = error instanceof Error ? error.message : 'Unknown error';
			console.error('Failed to generate SQL via RAG:', errorMessage);
			throw new Error(`API call failed: ${errorMessage}`);
		}
	};

	static async genAnno(nl_query: string, retrieve_res: FRQueryLLMResp[], resp_sql: string): Promise<SQLResult> {
		try {
			const response = await fetch(`${this.BASE_URL}/gen_anno`, {
				method: 'POST',
				headers: {
					'Content-Type': 'application/json',
				},
				body: JSON.stringify({ nl_query, retrieve_res, resp_sql }),
				// 添加超时设置
				// signal: AbortSignal.timeout(10000), // 10秒超时
			});

			if (!response.ok) {
				throw new Error(`HTTP错误! 状态码: ${response.status}`);
			}

			const data = await response.json();
			return data as SQLResult;
		} catch (error) {
			const errorMessage = error instanceof Error ? error.message : 'Unknown error';
			console.error('Failed to generate annotation:', errorMessage);
			throw new Error(`API call failed: ${errorMessage}`);
		}
	};

	static async modifyKnowledge(subquery: StructuredNode, downstream_subqueries: StructuredNode[], full_sql: string, user_inst: string): Promise<string> {
    try {
      const response = await fetch(`${this.BASE_URL}/modify_knowledge`, {
			method: 'POST',
			headers: {
				'Content-Type': 'application/json',
			},
			body: JSON.stringify({ subquery, downstream_subqueries, full_sql, user_inst }),
			signal: AbortSignal.timeout(20000), // 20秒超时
		});

		if (!response.ok) {
			const errorData = await response.json().catch(() => ({ error: `HTTP Error! Status: ${response.status}` }));
			throw new Error(errorData.error || `HTTP Error! Status: ${response.status}`);
		}

		const data = await response.json();
		if (data.error) {
			throw new Error(data.error);
		}
		return data.refined_sql;
    } catch (error) {
      const errorMessage = error instanceof Error ? error.message : 'Failed to fetch modified knowledge';
      console.error(errorMessage, error);
      throw new Error(errorMessage);
    }
  }

  static async deleteKnowledge(subquery: StructuredNode, downstream_subqueries: StructuredNode[], full_sql: string, user_inst: string): Promise<string> {
    try {
      const response = await fetch(`${this.BASE_URL}/delete_knowledge`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({ subquery, downstream_subqueries, full_sql, user_inst }),
        signal: AbortSignal.timeout(20000),
      });

      if (!response.ok) {
        const errorData = await response.json().catch(() => ({ error: `HTTP Error! Status: ${response.status}` }));
        throw new Error(errorData.error || `HTTP Error! Status: ${response.status}`);
      }

      const data = await response.json();
      if (data.error) {
        throw new Error(data.error);
      }
      return data.refined_sql;
    } catch (error) {
      const errorMessage = error instanceof Error ? error.message : 'Failed to delete knowledge';
      console.error(errorMessage, error);
      throw new Error(errorMessage);
    }
  }

  static async addKnowledge(subquery: StructuredNode | null, downstream_subqueries: StructuredNode[], full_sql: string, user_inst: string): Promise<string> {
    console.log(`addKnowledge: subquery: ${JSON.stringify(subquery)}, downstream_subqueries: ${JSON.stringify(downstream_subqueries)}, full_sql: ${full_sql}, user_inst: ${user_inst}`);
    try {
      const response = await fetch(`${this.BASE_URL}/add_knowledge`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({ subquery, downstream_subqueries, full_sql, user_inst }),
        signal: AbortSignal.timeout(20000),
      });

      if (!response.ok) {
        const errorData = await response.json().catch(() => ({ error: `HTTP Error! Status: ${response.status}` }));
        throw new Error(errorData.error || `HTTP Error! Status: ${response.status}`);
      }

      const data = await response.json();
      if (data.error) {
        throw new Error(data.error);
      }
      return data.refined_sql;
    } catch (error) {
      const errorMessage = error instanceof Error ? error.message : 'Failed to add knowledge';
      console.error(errorMessage, error);
      throw new Error(errorMessage);
    }
  }
}
