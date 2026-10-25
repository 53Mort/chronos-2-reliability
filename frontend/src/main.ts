import { createApp } from 'vue'
import { createRouter, createWebHistory } from 'vue-router'
import App from './App.vue'
import './style.css'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', name: 'overview', component: () => import('./views/Overview.vue') },
    { path: '/datasets', name: 'datasets', component: () => import('./views/Datasets.vue') },
    { path: '/forecast', name: 'forecast', component: () => import('./views/Forecast.vue') },
    { path: '/comparison', name: 'comparison', component: () => import('./views/Comparison.vue') },
    { path: '/reliability', name: 'reliability', component: () => import('./views/Reliability.vue') },
    { path: '/monitoring', name: 'monitoring', component: () => import('./views/Monitoring.vue') },
    { path: '/alerts', name: 'alerts', component: () => import('./views/Alerts.vue') },
    { path: '/history', name: 'history', component: () => import('./views/History.vue') },
    { path: '/settings', name: 'settings', component: () => import('./views/Settings.vue') },
    { path: '/screen', name: 'screen', component: () => import('./views/Screen.vue'), meta: { bare: true } },
    { path: '/:pathMatch(.*)*', redirect: '/' },
  ],
})

createApp(App).use(router).mount('#app')
