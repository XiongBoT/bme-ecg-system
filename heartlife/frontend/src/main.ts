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
    let mounted = false
    const open = async (path: string) => {
      if (mounted) {
        // Returning from ECG can reuse the very same Vue route.
        if (path === router.currentRoute.value.fullPath && router.currentRoute.value.path === '/journal') {
          window.dispatchEvent(new Event('ecg-journal-resume'))
        }
        return router.push(path)
      }
      view.use(router)
      await router.replace(path)
      view.mount(target)
      mounted = true
    }
    if (initial) await open(initial)
    return {
      today: () => api.get('/me/today'),
      exportLocal: () => api.get('/me/desktop-items'),
      replica: payload => api.post('/me/replica', {...payload, profile:auth.user?.id}),
      profile: () => auth.user?.id,
      importLocal: (item, base) => api.post('/me/offline', {profile:auth.user?.id, item, base}),
      open,
      destroy: () => { if (mounted) view.unmount(); setCsrfToken(null) },
    }
  }
}
