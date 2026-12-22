import { createApp, h } from 'vue'
import { RouterView } from 'vue-router'
import { useAuthStore } from './stores/auth'
import { createPinia } from 'pinia'
import App from './App.vue'
import { api, setCsrfToken } from './api/client'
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
if (!window.healthShell) {
  void start()
} else {
  window.healthShell.mount = async (target, ticket, initial) => {
    setCsrfToken(null)
    await api.post('/auth/workbench', { ticket })
    const view = createApp({ render: () => h(RouterView) })
    const pinia = createPinia()
    view.use(pinia)
    const auth = useAuthStore(pinia)
    await auth.bootstrap()
    if (!auth.isAuthenticated) throw Error('健康档案暂时无法读取')
    view.use(router)
    await router.replace(initial)
    view.mount(target)
    return {
      open: path => router.push(path),
      destroy: () => { view.unmount(); setCsrfToken(null) },
    }
  }
}
