<script setup lang="ts">
import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ArrowLeft, Compass, Map, User, Users } from 'lucide-vue-next'
import BrandLogo from '@/components/common/BrandLogo.vue'
import { useFriendsStore } from '@/stores/friends'
import { useTripsStore } from '@/stores/trips'

const route = useRoute()
const router = useRouter()
const friendsStore = useFriendsStore()
const tripsStore = useTripsStore()

const title = computed(() => String(route.meta.title ?? 'TripMaker'))
const showBack = computed(() => Boolean(route.meta.showBack))

const pendingTripsCount = computed(() => tripsStore.pendingInvitations.length)
const pendingFriendsCount = computed(() => friendsStore.incoming.length)

const tabs = computed(() => [
  { name: 'trips', to: '/', label: 'Voyages', icon: Map, badge: pendingTripsCount.value },
  { name: 'generate', to: '/generate', label: 'Générer', icon: Compass, badge: 0 },
  { name: 'friends', to: '/friends', label: 'Amis', icon: Users, badge: pendingFriendsCount.value },
  { name: 'profile', to: '/profile', label: 'Profil', icon: User, badge: 0 },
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
          <span v-if="tab.badge > 0" class="nav-badge tabular">{{ tab.badge }}</span>
        </RouterLink>
      </nav>
    </aside>

    <!-- Main column -->
    <div class="main-column">
      <header class="topbar">
        <div class="topbar-inner">
          <div class="topbar-left">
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

    <!-- Mobile bottom tab bar -->
    <nav class="tabbar" aria-label="Navigation mobile">
      <RouterLink
        v-for="tab in tabs"
        :key="tab.name"
        :to="tab.to"
        class="tab-link"
        :class="{ active: isActive(tab.name) }"
      >
        <span class="tab-icon-wrap">
          <component :is="tab.icon" :size="19" :stroke-width="1.5" />
          <span v-if="tab.badge > 0" class="tab-badge tabular">{{ tab.badge }}</span>
        </span>
        <span class="tab-label">{{ tab.label }}</span>
      </RouterLink>
    </nav>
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

.back-btn {
  width: 36px;
  height: 36px;
  margin-left: -8px;
  border: none;
  border-radius: var(--radius-control);
  background: transparent;
  color: var(--text);
  display: inline-flex;
  align-items: center;
  justify-content: center;
}

@media (hover: hover) and (pointer: fine) {
  .back-btn:hover {
    background: var(--surface-raised);
  }
}

.topbar-title {
  font-size: 17px;
  font-weight: 600;
  letter-spacing: -0.01em;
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
  padding: 16px 16px calc(var(--tabbar-h) + var(--safe-bottom) + 24px);
}

.tabbar {
  position: fixed;
  left: 0;
  right: 0;
  bottom: 0;
  z-index: 40;
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  height: calc(var(--tabbar-h) + var(--safe-bottom));
  padding-bottom: var(--safe-bottom);
  background: var(--surface);
  border-top: 1px solid var(--border);
}

.tab-link {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 4px;
  color: var(--text-muted);
  text-decoration: none;
  font-size: 12px;
  font-weight: 500;
  transition: color var(--t-fast) var(--ease);
}

.tab-link.active {
  color: var(--accent);
}

.tab-icon-wrap {
  position: relative;
  display: inline-flex;
}

.tab-badge {
  position: absolute;
  top: -5px;
  right: -10px;
  min-width: 16px;
  height: 16px;
  padding: 0 4px;
  border-radius: 999px;
  background: var(--accent);
  color: var(--accent-text);
  font-size: 10px;
  font-weight: 600;
  display: inline-flex;
  align-items: center;
  justify-content: center;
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
    gap: 10px;
    height: 40px;
    padding: 0 10px;
    border-radius: var(--radius-control);
    color: var(--text-secondary);
    text-decoration: none;
    font-size: 14px;
    font-weight: 500;
    transition: background-color var(--t-fast) var(--ease), color var(--t-fast) var(--ease);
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
  }

  .nav-badge {
    margin-left: auto;
    min-width: 20px;
    height: 20px;
    padding: 0 6px;
    border-radius: 999px;
    background: var(--accent);
    color: var(--accent-text);
    font-size: 11px;
    font-weight: 600;
    display: inline-flex;
    align-items: center;
    justify-content: center;
  }

  .topbar-inner {
    padding: 0 28px;
  }

  .content {
    padding: 24px 28px 40px;
  }

  .tabbar {
    display: none;
  }
}
</style>
