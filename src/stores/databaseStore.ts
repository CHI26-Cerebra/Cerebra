import { defineStore } from 'pinia';
import { CerebraAPI } from '@/api/httpClient';

interface DatabaseState {
  databases: DBInfo[];
  selectedDatabase: string | null;
  loading: boolean;
  error: string | null;
  dataDictionary: DataDict | null;
}

export const useDatabaseStore = defineStore('database', {
  state: (): DatabaseState => ({
    databases: [],
    selectedDatabase: null,
    loading: false,
    error: null,
    dataDictionary: null,
  }),
  actions: {
    async fetchDatabases() {
      this.loading = true;
      this.error = null;
      try {
        this.databases = await CerebraAPI.listDB();
        if (this.databases.length > 0) {
          // 默认选择toxicology
          await this.selectDatabase("toxicology");
        }
      } catch (error) {
        this.error = error instanceof Error ? error.message : '获取数据库列表失败';
      } finally {
        this.loading = false;
      }
    },
    async selectDatabase(dbName: string) {
      this.loading = true;
      this.error = null;
      try {
        await CerebraAPI.chooseDB(dbName);
        this.selectedDatabase = dbName;
        await this.fetchDataDictionary();
      } catch (error) {
        this.error = error instanceof Error ? error.message : `选择数据库 '${dbName}' 失败`;
        this.dataDictionary = null;
      } finally {
        this.loading = false;
      }
    },
    async fetchDataDictionary() {
      // 这里不设置loading，避免整个页面加载状态
      this.error = null;
      try {
        this.dataDictionary = await CerebraAPI.getDataDict(50);
      } catch (error) {
        this.error = error instanceof Error ? error.message : '获取数据字典失败';
        // 保留旧数据，避免界面闪烁
      }
    }
  },
});
