// 事件总线
class EventBus {
  private events = new Map<string, ((data: EventData) => void)[]>()

  // 监听事件
  on(event: string, callback: (data: EventData) => void) {
    if (!this.events.has(event)) {
      this.events.set(event, [])
    }
    this.events.get(event)!.push(callback)
  }

  // 移除监听
  off(event: string, callback: (data: EventData) => void) {
    if (this.events.has(event)) {
      const callbacks = this.events.get(event)!
      const index = callbacks.indexOf(callback)
      if (index > -1) {
        callbacks.splice(index, 1)
      }
    }
  }

  // 触发事件
  emit(event: string, data: EventData) {
    if (this.events.has(event)) {
      this.events.get(event)!.forEach(callback => {
        callback(data)
      })
    }
  }
}

// 创建全局事件总线实例
export const eventBus = new EventBus()
