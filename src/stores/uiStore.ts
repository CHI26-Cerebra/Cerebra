import { defineStore } from 'pinia';

export const useUIStore = defineStore('ui', {
  state: () => ({
    currentView: 'main' as 'main' | 'dataDictionary',
  }),
  actions: {
    toggleView() {
      this.currentView = this.currentView === 'main' ? 'dataDictionary' : 'main';
    },
  },
});
