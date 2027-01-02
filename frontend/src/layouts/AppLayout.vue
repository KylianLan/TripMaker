<script setup lang="ts">
import { computed, onUnmounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ArrowLeft, Compass, Map, Menu, Radio, Settings, User, Users, X } from 'lucide-vue-next'
import BrandLogo from '@/components/common/BrandLogo.vue'
import { useFriendsStore } from '@/stores/friends'
import { useLiveStore } from '@/stores/live'
import { useTripsStore } from '@/stores/trips'
import { isTauri } from '@/utils/platform'
import { lockScroll, unlockScroll } from '@/utils/scrollLock'

const route = useRoute()
const router = useRouter()
const friendsStore = useFriendsStore()
const liveStore = useLiveStore()
const tripsStore = useTripsStore()

const drawerOpen = ref(false)
let scrollLocked = false

const title = computed(() => String(route.meta.title ?? 'TripMaker'))
const showBack = computed(() => Boolean(route.meta.showBack))

const showLiveMap = isTauri()
const pendingTripsCount = computed(() => tripsStore.pendingInvitations.length)
const pendingFriendsCount = computed(() => friendsStore.incoming.length)
const pendingLiveSyncCount = computed(() => (showLiveMap ? liveStore.totalPendingSync : 0))
const totalBadges = computed(
  () => pendingTripsCount.value + pendingFriendsCount.value + pendingLiveSyncCount.value,
)

const handleKeydown = (e: KeyboardEvent): void => {
  if (e.key === 'Escape' && drawerOpen.value) {
    drawerOpen.value = false
  }
}

watch(drawerOpen, (open) => {
  if (open && !scrollLocked) {
    lockScroll()
    scrollLocked = true
    window.addEventListener('keydown', handleKeydown)
  } else if (!open && scrollLocked) {
    unlockScroll()
    scrollLocked = false
    window.removeEventListener('keydown', handleKeydown)
  }
})

watch(
  () => route.fullPath,
  () => {
    drawerOpen.value = false
  },
)

onUnmounted(() => {
  if (scrollLocked) {
    unlockScroll()
    scrollLocked = false
  }
  window.removeEventListener('keydown', handleKeydown)
})

const tabs = computed(() => [
  { name: 'trips', to: '/', label: 'Voyages', icon: Map, badge: pendingTripsCount.value },
  { name: 'generate', to: '/generate', label: 'Générer', icon: Compass, badge: 0 },
  ...(showLiveMap
    ? [{ name: 'live-map', to: '/live', label: 'Carte live', icon: Radio, badge: pendingLiveSyncCount.value }]
    : []),
  { name: 'friends', to: '/friends', label: 'Amis', icon: Users, badge: pendingFriendsCount.value },
  { name: 'profile', to: '/profile', label: 'Profil', icon: User, badge: 0 },
  { name: 'settings', to: '/settings', label: 'Paramètres', icon: Settings, badge: 0 },
])

function isActive(tabName: string): boolean {
  const current = String(route.name ?? '')
  if (tabName === 'trips') {
    return current === 'trips' || current === 'trip-detail' || current === 'recap'
  }
  return current === tabName
}

function goBack(): void {
  if (window.history.length > 1) {
    router.back()
  } else {
    void router.push('/')
  }
}
</script>

<template>
  <div class="app-layout">
    <!-- Desktop left rail -->
    <aside class="rail" aria-label="Navigation principale">
      <div class="rail-brand">
        <BrandLogo :size="28" />
      </div>
      <nav class="rail-nav">
        <RouterLink
          v-for="tab in tabs"
          :key="tab.name"
          :to="tab.to"
          class="rail-link"
          :class="{ active: isActive(tab.name) }"
        >
          <component :is="tab.icon" :size="18" :stroke-width="1.5" />
          <span>{{ tab.label }}</span>
          <span v-if="tab.badge > 0" class="nav-badge mono">{{ tab.badge }}</span>
        </RouterLink>
      </nav>
    </aside>

    <!-- Main column -->
    <div class="main-column">
      <header class="topbar">
        <div class="topbar-inner">
          <div class="topbar-left">
            <button
              type="button"
              class="menu-btn"
              aria-label="Ouvrir le menu"
              :aria-expanded="drawerOpen"
              @click="drawerOpen = true"
            >
              <Menu :size="18" :stroke-width="1.5" />
              <span v-if="totalBadges > 0" class="menu-dot" aria-hidden="true" />
            </button>
            <button
              v-if="showBack"
              type="button"
              class="back-btn"
              aria-label="Retour"
              @click="goBack"
            >
              <ArrowLeft :size="18" :stroke-width="1.5" />
            </button>
            <h1 class="topbar-title">{{ title }}</h1>
          </div>
          <div id="topbar-actions" class="topbar-actions" />
        </div>
      </header>

      <main class="content">
        <slot />
      </main>
    </div>

    <!-- Mobile slide-in left sidebar drawer -->
    <Transition name="drawer">
      <div v-if="drawerOpen" class="drawer-root" role="dialog" aria-modal="true" aria-label="Menu de navigation">
        <div class="drawer-backdrop" @click="drawerOpen = false" />
        <aside class="mobile-drawer">
          <div class="drawer-head">
            <BrandLogo :size="26" />
            <button
              type="button"
              class="drawer-close"
              aria-label="Fermer le menu"
              @click="drawerOpen = false"
            >
              <X :size="18" :stroke-width="1.5" />
            </button>
          </div>
          <nav class="drawer-nav">
            <RouterLink
              v-for="tab in tabs"
              :key="tab.name"
              :to="tab.to"
              class="drawer-link"
              :class="{ active: isActive(tab.name) }"
              @click="drawerOpen = false"
            >
              <component :is="tab.icon" :size="18" :stroke-width="1.5" />
              <span>{{ tab.label }}</span>
              <span v-if="tab.badge > 0" class="drawer-badge mono">{{ tab.badge }}</span>
            </RouterLink>
          </nav>
        </aside>
      </div>
    </Transition>
  </div>
</template>

<style scoped>
.app-layout {
  min-height: 100dvh;
  display: flex;
  background: var(--bg);
}

.rail {
  display: none;
}

.main-column {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
}

.topbar {
  position: sticky;
  top: 0;
  z-index: 30;
  padding-top: var(--safe-top);
  background: var(--surface);
  border-bottom: 1px solid var(--border);
}

.topbar-inner {
  height: var(--topbar-h);
  max-width: 1200px;
  margin: 0 auto;
  padding: 0 16px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}

.topbar-left {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
}

.menu-btn {
  position: relative;
  width: 36px;
  height: 36px;
  margin-left: -4px;
  border: none;
  border-radius: var(--radius-control);
  background: transparent;
  color: var(--text);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}

.menu-btn:active {
  background: var(--surface-raised);
}

.menu-dot {
  position: absolute;
  top: 6px;
  right: 6px;
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: var(--accent);
  border: 1.5px solid var(--surface);
}

.back-btn {
  width: 36px;
  height: 36px;
  margin-left: -4px;
  border: none;
  border-radius: var(--radius-control);
  background: transparent;
  color: var(--text);
  display: inline-flex;
  align-items: center;
  justify-content: center;
}

@media (hover: hover) and (pointer: fine) {
  .menu-btn:hover,
  .back-btn:hover {
    background: var(--surface-raised);
  }
}

.topbar-title {
  font-size: 16px;
  font-weight: 500;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.topbar-actions {
  display: flex;
  align-items: center;
  gap: 8px;
}

.content {
  flex: 1;
  width: 100%;
  max-width: 1200px;
  margin: 0 auto;
  padding: 16px 16px calc(var(--safe-bottom) + 24px);
}

/* Mobile slide-in left drawer */
.drawer-root {
  position: fixed;
  inset: 0;
  z-index: 60;
  display: flex;
}

.drawer-backdrop {
  position: fixed;
  inset: 0;
  background: rgba(31, 27, 22, 0.36);
}

.mobile-drawer {
  position: relative;
  z-index: 1;
  width: min(280px, 82vw);
  height: 100%;
  background: var(--surface);
  border-right: 1px solid var(--border);
  box-shadow: var(--shadow-float);
  padding: calc(16px + var(--safe-top)) 12px calc(16px + var(--safe-bottom));
  display: flex;
  flex-direction: column;
  gap: 24px;
}

.drawer-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 0 4px 0 8px;
}

.drawer-close {
  width: 36px;
  height: 36px;
  border: none;
  border-radius: var(--radius-control);
  background: transparent;
  color: var(--text-secondary);
  display: inline-flex;
  align-items: center;
  justify-content: center;
}

.drawer-close:active {
  background: var(--surface-raised);
}

.drawer-nav {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.drawer-link {
  display: flex;
  align-items: center;
  gap: 12px;
  min-height: 44px;
  padding: 0 12px;
  border: 1px solid transparent;
  border-radius: var(--radius-control);
  color: var(--text-secondary);
  text-decoration: none;
  font-size: 15px;
  font-weight: 500;
  transition: background-color var(--t-fast) var(--ease), color var(--t-fast) var(--ease), border-color var(--t-fast) var(--ease);
}

.drawer-link.active {
  background: var(--accent-soft);
  color: var(--accent);
  border-color: var(--accent-border);
}

.drawer-badge {
  margin-left: auto;
  height: 20px;
  min-width: 20px;
  padding: 0 6px;
  border-radius: var(--radius-chip);
  background: var(--accent-soft);
  color: var(--accent);
  font-family: var(--font-mono);
  font-size: 12px;
  font-weight: 500;
  font-variant-numeric: tabular-nums;
  display: inline-flex;
  align-items: center;
  justify-content: center;
}

.drawer-enter-active,
.drawer-leave-active {
  transition: opacity 220ms var(--ease);
}

.drawer-enter-active .mobile-drawer,
.drawer-leave-active .mobile-drawer {
  transition: transform 260ms var(--ease);
}

.drawer-enter-from,
.drawer-leave-to {
  opacity: 0;
}

.drawer-enter-from .mobile-drawer,
.drawer-leave-to .mobile-drawer {
  transform: translateX(-100%);
}

@media (min-width: 901px) {
  .rail {
    display: flex;
    flex-direction: column;
    position: sticky;
    top: 0;
    height: 100dvh;
    width: var(--rail-w);
    flex-shrink: 0;
    background: var(--surface);
    border-right: 1px solid var(--border);
    padding: 16px 12px;
    gap: 24px;
  }

  .rail-brand {
    padding: 4px 8px;
  }

  .rail-nav {
    display: flex;
    flex-direction: column;
    gap: 4px;
  }

  .rail-link {
    display: flex;
    align-items: center;
    gap: 12px;
    height: 36px;
    padding: 0 12px;
    border: 1px solid transparent;
    border-radius: var(--radius-control);
    color: var(--text-secondary);
    text-decoration: none;
    font-size: 14px;
    font-weight: 500;
    transition: background-color var(--t-fast) var(--ease), color var(--t-fast) var(--ease), border-color var(--t-fast) var(--ease);
  }

  @media (hover: hover) and (pointer: fine) {
    .rail-link:hover {
      background: var(--surface-raised);
      color: var(--text);
    }
  }

  .rail-link.active {
    background: var(--accent-soft);
    color: var(--accent);
    border-color: var(--accent-border);
  }

  .nav-badge {
    margin-left: auto;
    height: 20px;
    min-width: 20px;
    padding: 0 6px;
    border-radius: var(--radius-chip);
    background: var(--accent-soft);
    color: var(--accent);
    font-family: var(--font-mono);
    font-size: 12px;
    font-weight: 500;
    font-variant-numeric: tabular-nums;
    display: inline-flex;
    align-items: center;
    justify-content: center;
  }

  .topbar-inner {
    padding: 0 24px;
  }

  .content {
    padding: 24px 24px 40px;
  }

  .menu-btn,
  .drawer-root {
    display: none;
  }
}
</style>
