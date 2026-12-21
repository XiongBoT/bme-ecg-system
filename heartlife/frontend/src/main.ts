import { createApp } from 'vue'
import { createPinia } from 'pinia'
import App from './App.vue'
import { api } from './api/client'
import router from './router'
import './styles/theme.css'

const app = createApp(App)
app.use(createPinia())
async function start() {
  const match = /^#workspace=([\w-]{43})$/.exec(location.hash)
  if (match) {
    history.replaceState(null, '', location.pathname)
    try {
      await api.post('/auth/workbench', { ticket: match[1] })
    } catch {
      document.querySelector('#app')!.textContent = '连接已过期，请返回工作台后重新进入心伴。'
      return
    }
  }
  app.use(router)
  app.mount('#app')
}
void start()
