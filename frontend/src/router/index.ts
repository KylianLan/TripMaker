import { createRouter, createWebHashHistory, type RouteRecordRaw } from 'vue-router'
import { useAuthStore } from '@/stores/auth'
import { isTauri } from '@/utils/platform'

const routes: RouteRecordRaw[] = [
  {
    path: '/login',
    name: 'login',
    component: () => import('@/views/LoginView.vue'),
    meta: { public: true, layout: 'auth', title: 'Connexion' },
  },
  {
    path: '/register',
    name: 'register',
    component: () => import('@/views/RegisterView.vue'),
    meta: { public: true, layout: 'auth', title: 'Inscription' },
  },
  {
    path: '/verify-email',
    name: 'verify-email',
    component: () => import('@/views/VerifyEmailView.vue'),
    meta: { public: true, allowUnverified: true, layout: 'auth', title: 'Vérification' },
  },
  {
    path: '/',
    name: 'trips',
    component: () => import('@/views/TripsView.vue'),
    meta: { title: 'Voyages' },
  },
  {
    path: '/generate',
    name: 'generate',
    component: () => import('@/views/GeneratorView.vue'),
    meta: { title: 'Nouveau voyage' },
  },
  {
    path: '/live',
    name: 'live-map',
    component: () => import('@/views/LiveMapView.vue'),
    meta: { layout: 'nav', title: 'Carte live', tauriOnly: true },
  },
  {
    path: '/trips/:id',
    name: 'trip-detail',
    component: () => import('@/views/TripDetailView.vue'),
    meta: { title: 'Détail du voyage', showBack: true },
  },
  {
    path: '/trips/:id/navigate',
    name: 'trip-navigate',
    component: () => import('@/views/NavigationView.vue'),
    meta: { layout: 'nav', title: 'Guidage' },
  },
  {
    path: '/friends',
    name: 'friends',
    component: () => import('@/views/FriendsView.vue'),
    meta: { title: 'Amis' },
  },
  {
    path: '/recap',
    name: 'recap',
    component: () => import('@/views/PastRecapView.vue'),
    meta: { title: 'Souvenirs passés', showBack: true },
  },
  {
    path: '/profile',
    name: 'profile',
    component: () => import('@/views/ProfileView.vue'),
    meta: { title: 'Profil' },
  },
  {
    path: '/settings',
    name: 'settings',
    component: () => import('@/views/SettingsView.vue'),
    meta: { title: 'Paramètres' },
  },
  {
    path: '/:pathMatch(.*)*',
    redirect: '/',
  },
]

const router = createRouter({
  history: createWebHashHistory(),
  routes,
  scrollBehavior: () => ({ top: 0 }),
})

router.beforeEach(async (to) => {
  const auth = useAuthStore()
  if (!auth.initialized) {
    await auth.init()
  }

  if (to.meta.public) {
    if (auth.isAuthenticated && auth.isVerified && (to.name === 'login' || to.name === 'register')) {
      return { path: '/' }
    }
    return true
  }

  if (!auth.isAuthenticated) {
    return { path: '/login', query: to.fullPath !== '/' ? { redirect: to.fullPath } : undefined }
  }

  if (auth.user && !auth.isVerified && !to.meta.allowUnverified) {
    return { path: '/verify-email' }
  }

  if (to.meta.tauriOnly && !isTauri()) {
    return { path: '/' }
  }

  return true
})

export default router
