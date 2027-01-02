<script setup lang="ts">
import { computed } from 'vue'
import {
  AlertTriangle,
  ArrowLeft,
  Circle,
  LocateFixed,
  Navigation,
  Pause,
  Play,
  Route,
  Search,
  Square,
  Volume2,
  VolumeX,
  WifiOff,
  X,
} from 'lucide-vue-next'
import ManeuverIcon from '@/components/navigation/ManeuverIcon.vue'
import LaneGuidanceBar from '@/components/navigation/LaneGuidanceBar.vue'
import { useLiveStore } from '@/stores/live'
import { useNavigationStore } from '@/stores/navigation'
import { useSettingsStore } from '@/stores/settings'
import { formatDistance, formatDuration, formatEta } from '@/utils/format'

withDefaults(
  defineProps<{
    dark?: boolean
    isGuiding?: boolean
    showRecenter?: boolean
    isOffline?: boolean
    destinationLabel?: string | null
  }>(),
  {
    dark: true,
    isGuiding: false,
    showRecenter: false,
    isOffline: false,
    destinationLabel: null,
  },
)

const emit = defineEmits<{
  back: []
  recenter: []
  openRoute: []
  exitRoute: []
  openReport: []
  startRecord: []
  pauseRecord: []
  resumeRecord: []
  stopRecord: []
  startSim: []
  toggleSimPause: []
  setSimSpeed: [speed: 1 | 5 | 10]
}>()

const live = useLiveStore()
const nav = useNavigationStore()
const settings = useSettingsStore()

const speeds: (1 | 5 | 10)[] = [1, 5, 10]

const isRecordingActive = computed(
  () => live.status === 'recording' || live.status === 'paused',
)

const formattedTimer = computed(() => {
  const totalSec = live.durationSeconds
  const hours = Math.floor(totalSec / 3600)
  const mins = Math.floor((totalSec % 3600) / 60)
  const secs = totalSec % 60
  if (hours > 0) {
    return `${hours}:${String(mins).padStart(2, '0')}:${String(secs).padStart(2, '0')}`
  }
  return `${String(mins).padStart(2, '0')}:${String(secs).padStart(2, '0')}`
})
</script>

<template>
  <!-- Top HUD (aligned with NavHud) -->
  <header class="hud-top" :class="{ 'hud-light': !dark }">
    <div v-if="isGuiding" class="maneuver-stack">
      <div class="maneuver-card" :class="{ 'has-lanes': nav.activeLanes.length >= 2 }">
        <div class="maneuver-icon">
          <ManeuverIcon :type="nav.currentManeuver?.type" :size="30" />
        </div>
        <div class="maneuver-body">
          <div class="maneuver-dist mono">
            {{ formatDistance(nav.distanceToNextManeuver) }}
          </div>
          <div class="maneuver-instruction">
            {{
              nav.currentManeuver?.instruction ||
              (nav.currentManeuver?.street_names?.join(', ') || 'Suivez l’itinéraire')
            }}
          </div>
        </div>
        <button
          type="button"
          class="hud-close"
          aria-label="Quitter le guidage"
          @click="emit('exitRoute')"
        >
          <X :size="18" :stroke-width="1.5" />
        </button>
      </div>

      <LaneGuidanceBar
        v-if="nav.activeLanes.length >= 2"
        :lanes="nav.activeLanes"
        :dark="dark"
      />
    </div>

    <div v-else class="maneuver-stack">
      <div class="roam-bar">
        <button
          type="button"
          class="roam-back-btn"
          aria-label="Retour"
          title="Retour"
          @click="emit('back')"
        >
          <ArrowLeft :size="18" :stroke-width="1.5" />
        </button>
        <button type="button" class="search-trigger" @click="emit('openRoute')">
          <Search :size="16" :stroke-width="1.5" class="search-icon" />
          <span class="search-label">
            {{ destinationLabel || 'Choisir un itinéraire' }}
          </span>
        </button>
      </div>
    </div>

    <div v-if="isGuiding && (nav.offRoute || nav.rerouting)" class="hud-alert">
      {{ nav.rerouting ? 'Recalcul de l’itinéraire' : 'Hors itinéraire — retour sur la trace' }}
    </div>

    <div v-if="isOffline || live.totalPendingSync > 0" class="status-pills">
      <span v-if="isOffline" class="status-pill is-offline">
        <WifiOff :size="14" :stroke-width="1.5" />
        Hors-ligne — trace enregistrée localement
      </span>
      <span v-else-if="live.totalPendingSync > 0" class="status-pill is-sync mono">
        {{ live.totalPendingSync }} en attente de synchro
      </span>
    </div>
  </header>

  <!-- Bottom HUD (aligned with NavHud) -->
  <footer class="hud-bottom" :class="{ 'hud-light': !dark }">
    <div class="hud-floating-row">
      <div class="speed-cluster" aria-label="Vitesse actuelle et limitation">
        <div
          v-if="nav.speedLimitKmh !== null"
          class="speed-limit-sign mono"
          :aria-label="`Limitation ${nav.speedLimitKmh} km/h`"
        >
          {{ nav.speedLimitKmh }}
        </div>
        <div
          class="current-speed-badge"
          :class="{
            'is-over':
              nav.speedLimitKmh !== null && nav.currentSpeedKmh > nav.speedLimitKmh + 3,
          }"
          :aria-label="`Vitesse actuelle ${nav.currentSpeedKmh} km/h`"
        >
          <span class="current-speed-val mono">{{ nav.currentSpeedKmh }}</span>
          <span class="current-speed-unit">km/h</span>
        </div>
      </div>

      <Transition name="slide-up">
        <button v-if="showRecenter" type="button" class="recenter-pill" @click="emit('recenter')">
          <LocateFixed :size="16" :stroke-width="1.5" />
          <span>Recentrer</span>
        </button>
      </Transition>
    </div>

    <div class="hud-panel">
      <!-- Guiding stats row (identical to NavHud) -->
      <div v-if="isGuiding" class="stats-row">
        <div class="stat">
          <span class="stat-val mono">{{ formatDistance(nav.remainingDistanceMeters) }}</span>
          <span class="stat-lbl">restants</span>
        </div>
        <div class="stat">
          <span class="stat-val mono">{{ formatDuration(nav.remainingDurationSeconds) }}</span>
          <span class="stat-lbl">durée</span>
        </div>
        <div class="stat">
          <span class="stat-val mono">{{ formatEta(nav.remainingDurationSeconds) }}</span>
          <span class="stat-lbl">arrivée</span>
        </div>
        <button
          type="button"
          class="hud-icon-btn"
          :class="{ muted: !settings.voiceEnabled }"
          :aria-label="settings.voiceEnabled ? 'Couper la voix' : 'Activer la voix'"
          @click="settings.setVoiceEnabled(!settings.voiceEnabled)"
        >
          <Volume2 v-if="settings.voiceEnabled" :size="18" :stroke-width="1.5" />
          <VolumeX v-else :size="18" :stroke-width="1.5" />
        </button>
      </div>

      <!-- Compact recording telemetry when both guiding and recording -->
      <div v-if="isGuiding && isRecordingActive" class="rec-strip">
        <div class="rec-badge" :class="{ paused: live.status === 'paused' }">
          <span class="rec-dot" aria-hidden="true" />
          <span>{{ live.status === 'paused' ? 'En pause' : 'Enregistrement' }}</span>
        </div>
        <span class="rec-metric mono">{{ formattedTimer }}</span>
        <span class="rec-sep">·</span>
        <span class="rec-metric mono">{{ formatDistance(live.distanceMeters) }}</span>
      </div>

      <!-- Free-roam recording stats row (same .stat columns as NavHud) -->
      <div v-if="!isGuiding && isRecordingActive" class="stats-row">
        <div class="stat">
          <span class="stat-val mono">{{ formatDistance(live.distanceMeters) }}</span>
          <span class="stat-lbl">distance</span>
        </div>
        <div class="stat">
          <span class="stat-val mono">{{ formattedTimer }}</span>
          <span class="stat-lbl">durée</span>
        </div>
        <div class="stat">
          <span class="stat-val mono">{{ live.averageSpeedKmh }} km/h</span>
          <span class="stat-lbl">moyenne</span>
        </div>
        <div class="rec-status-pill" :class="{ paused: live.status === 'paused' }">
          <span class="rec-dot" aria-hidden="true" />
          <span>{{ live.status === 'paused' ? 'Pause' : 'REC' }}</span>
        </div>
      </div>

      <!-- Live actions row (same .ctrl-btn styling as NavHud) -->
      <div class="controls-row">
        <template v-if="!isRecordingActive">
          <button type="button" class="ctrl-btn ctrl-accent" @click="emit('startRecord')">
            <Circle :size="16" :stroke-width="1.5" fill="currentColor" />
            Enregistrer
          </button>
        </template>
        <template v-else>
          <button
            type="button"
            class="ctrl-btn"
            @click="live.status === 'recording' ? emit('pauseRecord') : emit('resumeRecord')"
          >
            <Pause v-if="live.status === 'recording'" :size="16" :stroke-width="1.5" />
            <Play v-else :size="16" :stroke-width="1.5" />
            {{ live.status === 'recording' ? 'Pause' : 'Reprendre' }}
          </button>
          <button type="button" class="ctrl-btn ctrl-danger" @click="emit('stopRecord')">
            <Square :size="16" :stroke-width="1.5" fill="currentColor" />
            Stop
          </button>
        </template>

        <button
          type="button"
          class="ctrl-btn"
          :class="{ 'ctrl-accent': isGuiding }"
          @click="emit('openRoute')"
        >
          <Navigation v-if="isGuiding" :size="16" :stroke-width="1.5" />
          <Route v-else :size="16" :stroke-width="1.5" />
          Itinéraire
        </button>

        <button
          type="button"
          class="ctrl-btn"
          aria-label="Signaler sur la route"
          @click="emit('openReport')"
        >
          <AlertTriangle :size="16" :stroke-width="1.5" />
          Signaler
        </button>
      </div>

      <!-- Guiding simulation & exit row (identical to NavHud) -->
      <div v-if="isGuiding" class="controls-row">
        <template v-if="nav.isSimulating">
          <button type="button" class="ctrl-btn" @click="emit('toggleSimPause')">
            <Play v-if="nav.isPaused" :size="16" :stroke-width="1.5" />
            <Pause v-else :size="16" :stroke-width="1.5" />
            {{ nav.isPaused ? 'Reprendre' : 'Pause' }}
          </button>
          <div class="speed-group" role="group" aria-label="Vitesse de simulation">
            <button
              v-for="sp in speeds"
              :key="sp"
              type="button"
              class="speed-btn mono"
              :class="{ active: nav.simulationSpeed === sp }"
              @click="emit('setSimSpeed', sp)"
            >
              {{ sp }}x
            </button>
          </div>
          <button type="button" class="ctrl-btn ctrl-danger" @click="emit('exitRoute')">
            <Square :size="16" :stroke-width="1.5" />
            Quitter
          </button>
        </template>
        <template v-else>
          <button type="button" class="ctrl-btn ctrl-accent" @click="emit('startSim')">
            <Play :size="16" :stroke-width="1.5" />
            Simuler le trajet
          </button>
          <button type="button" class="ctrl-btn ctrl-danger" @click="emit('exitRoute')">
            <Square :size="16" :stroke-width="1.5" />
            Quitter
          </button>
        </template>
      </div>
    </div>
  </footer>
</template>

<style scoped>
.hud-top {
  position: absolute;
  top: 0;
  left: 0;
  right: 0;
  z-index: 20;
  padding: calc(12px + var(--safe-top)) 12px 0;
  display: flex;
  flex-direction: column;
  gap: 8px;
  pointer-events: none;
}

.maneuver-stack {
  max-width: 640px;
  width: 100%;
  margin: 0 auto;
  display: flex;
  flex-direction: column;
}

.maneuver-card {
  pointer-events: auto;
  display: flex;
  align-items: center;
  gap: 12px;
  width: 100%;
  padding: 12px 16px;
  border-radius: var(--radius-panel);
  background: var(--nav-banner);
  border: 1px solid rgba(255, 255, 255, 0.12);
  color: #f4f7f5;
  box-shadow: var(--shadow-hud-dark);
  transition: background-color 280ms var(--ease), color 280ms var(--ease);
}

.maneuver-card.has-lanes {
  border-radius: var(--radius-panel) var(--radius-panel) 0 0;
  box-shadow: none;
}

.hud-light .maneuver-card {
  background: var(--accent);
  border-color: rgba(255, 255, 255, 0.18);
  color: #ffffff;
  box-shadow: var(--shadow-hud-light);
}

.maneuver-icon {
  width: 48px;
  height: 48px;
  border-radius: var(--radius-control);
  background: rgba(255, 255, 255, 0.14);
  color: #ffffff;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}

.maneuver-body {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.maneuver-dist {
  font-size: 28px;
  font-weight: 600;
  line-height: 1.08;
  color: #ffffff;
}

.maneuver-instruction {
  font-size: 14px;
  font-weight: 500;
  color: rgba(255, 255, 255, 0.9);
  line-height: 1.3;
}

.hud-close {
  width: 40px;
  height: 40px;
  border-radius: var(--radius-control);
  border: none;
  background: rgba(255, 255, 255, 0.14);
  color: #ffffff;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}

@media (hover: hover) and (pointer: fine) {
  .hud-close:hover {
    background: rgba(255, 255, 255, 0.24);
  }
}

.roam-bar {
  pointer-events: auto;
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 6px;
  border-radius: var(--radius-panel);
  background: var(--nav-card);
  border: 1px solid var(--nav-border);
  box-shadow: var(--shadow-hud-dark);
  transition: background-color 280ms var(--ease), border-color 280ms var(--ease);
}

.hud-light .roam-bar {
  background: var(--surface);
  border-color: var(--border);
  box-shadow: var(--shadow-hud-light);
}

.roam-back-btn {
  width: 40px;
  height: 40px;
  flex-shrink: 0;
  border-radius: var(--radius-control);
  border: 1px solid var(--nav-border);
  background: var(--nav-raised);
  color: var(--nav-text);
  display: inline-flex;
  align-items: center;
  justify-content: center;
}

.hud-light .roam-back-btn {
  border-color: var(--border);
  background: var(--surface-raised);
  color: var(--text);
}

.search-trigger {
  flex: 1;
  min-width: 0;
  height: 40px;
  padding: 0 12px;
  border-radius: var(--radius-control);
  border: none;
  background: transparent;
  color: var(--nav-text);
  display: flex;
  align-items: center;
  gap: 8px;
  text-align: left;
}

.hud-light .search-trigger {
  color: var(--text);
}

.search-icon {
  color: var(--nav-accent);
  flex-shrink: 0;
}

.hud-light .search-icon {
  color: var(--accent);
}

.search-label {
  font-size: 14px;
  font-weight: 500;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  color: var(--nav-secondary);
}

.hud-light .search-label {
  color: var(--text-secondary);
}

.hud-alert {
  pointer-events: auto;
  max-width: 640px;
  width: 100%;
  margin: 0 auto;
  padding: 8px 16px;
  border-radius: var(--radius-control);
  background: var(--nav-warning);
  color: #12110f;
  font-size: 13px;
  font-weight: 600;
  text-align: center;
}

.status-pills {
  max-width: 640px;
  width: 100%;
  margin: 0 auto;
  display: flex;
  justify-content: center;
}

.status-pill {
  pointer-events: auto;
  display: inline-flex;
  align-items: center;
  gap: 8px;
  height: 28px;
  padding: 0 12px;
  border-radius: var(--radius-chip);
  font-size: 12px;
  font-weight: 500;
}

.status-pill.is-offline {
  background: var(--nav-warning);
  color: #12110f;
}

.hud-light .status-pill.is-offline {
  background: var(--warning-soft);
  border: 1px solid rgba(154, 99, 17, 0.24);
  color: var(--warning);
}

.status-pill.is-sync {
  background: var(--nav-card);
  border: 1px solid var(--nav-border);
  color: var(--nav-secondary);
}

.hud-light .status-pill.is-sync {
  background: var(--surface);
  border: 1px solid var(--border);
  color: var(--text-secondary);
}

.hud-bottom {
  position: absolute;
  left: 0;
  right: 0;
  bottom: 0;
  z-index: 20;
  padding: 0 12px calc(12px + var(--safe-bottom));
  pointer-events: none;
}

.hud-floating-row {
  max-width: 640px;
  width: 100%;
  margin: 0 auto 12px;
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 12px;
  pointer-events: none;
}

.speed-cluster {
  pointer-events: auto;
  display: inline-flex;
  align-items: center;
  gap: 8px;
}

.speed-limit-sign {
  width: 48px;
  height: 48px;
  border-radius: 50%;
  background: #ffffff;
  border: 4px solid var(--nav-speed-sign);
  color: #12110f;
  font-size: 16px;
  font-weight: 600;
  line-height: 1;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  box-shadow: var(--shadow-hud-dark);
  flex-shrink: 0;
}

.current-speed-badge {
  min-width: 52px;
  height: 48px;
  padding: 0 12px;
  border-radius: var(--radius-card);
  background: var(--nav-card);
  border: 1px solid var(--nav-border);
  color: var(--nav-text);
  display: inline-flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  box-shadow: var(--shadow-hud-dark);
  transition: background-color 220ms var(--ease), border-color 220ms var(--ease), color 220ms var(--ease);
}

.hud-light .current-speed-badge {
  background: var(--surface);
  border-color: var(--border);
  color: var(--text);
  box-shadow: var(--shadow-hud-light);
}

.current-speed-badge.is-over {
  background: var(--nav-speed-over);
  border-color: var(--nav-speed-sign);
  color: #ffffff;
}

.current-speed-val {
  font-size: 18px;
  font-weight: 600;
  line-height: 1;
}

.current-speed-unit {
  font-size: 11px;
  font-weight: 400;
  line-height: 1.1;
  opacity: 0.78;
}

.recenter-pill {
  pointer-events: auto;
  min-height: 40px;
  padding: 0 16px;
  border-radius: var(--radius-control);
  background: var(--nav-card);
  border: 1px solid rgba(79, 179, 132, 0.45);
  color: var(--nav-accent);
  font-size: 13px;
  font-weight: 500;
  display: inline-flex;
  align-items: center;
  gap: 8px;
  box-shadow: var(--shadow-hud-dark);
  transition: background-color var(--t-fast) var(--ease), border-color var(--t-fast) var(--ease), color var(--t-fast) var(--ease);
}

.hud-light .recenter-pill {
  background: var(--surface);
  border-color: rgba(31, 92, 67, 0.25);
  color: var(--accent);
  box-shadow: var(--shadow-hud-light);
}

.recenter-pill:active {
  background: var(--nav-raised);
}

.hud-light .recenter-pill:active {
  background: var(--surface-raised);
}

@media (hover: hover) and (pointer: fine) {
  .recenter-pill:hover {
    background: var(--nav-raised);
  }
  .hud-light .recenter-pill:hover {
    background: var(--surface-raised);
  }
}

.hud-panel {
  pointer-events: auto;
  max-width: 640px;
  width: 100%;
  margin: 0 auto;
  padding: 12px 16px;
  border-radius: var(--radius-panel);
  background: var(--nav-card);
  border: 1px solid var(--nav-border);
  box-shadow: var(--shadow-hud-dark);
  display: flex;
  flex-direction: column;
  gap: 12px;
  transition: background-color 280ms var(--ease), border-color 280ms var(--ease);
}

.hud-light .hud-panel {
  background: var(--surface);
  border-color: var(--border);
  box-shadow: var(--shadow-hud-light);
}

.stats-row {
  display: flex;
  align-items: center;
  gap: 16px;
}

.stat {
  display: flex;
  flex-direction: column;
  gap: 1px;
  min-width: 0;
}

.stat-val {
  font-size: 18px;
  font-weight: 500;
  color: var(--nav-text);
}

.hud-light .stat-val {
  color: var(--text);
}

.stat-lbl {
  font-size: 11px;
  color: var(--nav-muted);
}

.hud-light .stat-lbl {
  color: var(--text-muted);
}

.hud-icon-btn {
  margin-left: auto;
  width: 44px;
  height: 44px;
  border-radius: var(--radius-control);
  border: 1px solid var(--nav-border);
  background: var(--nav-raised);
  color: var(--nav-accent);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}

.hud-light .hud-icon-btn {
  border-color: var(--border);
  background: var(--surface-raised);
  color: var(--accent);
}

.hud-icon-btn.muted {
  color: var(--nav-muted);
}

.hud-light .hud-icon-btn.muted {
  color: var(--text-muted);
}

.rec-strip {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 6px 10px;
  border-radius: var(--radius-control);
  background: var(--nav-raised);
  border: 1px solid var(--nav-border);
  color: var(--nav-text);
  font-size: 12px;
  font-weight: 500;
}

.hud-light .rec-strip {
  background: var(--surface-raised);
  border-color: var(--border);
  color: var(--text);
}

.rec-status-pill {
  margin-left: auto;
  display: inline-flex;
  align-items: center;
  gap: 6px;
  height: 28px;
  padding: 0 10px;
  border-radius: var(--radius-chip);
  background: var(--nav-raised);
  border: 1px solid var(--nav-border);
  font-size: 12px;
  font-weight: 500;
  color: var(--nav-danger);
}

.hud-light .rec-status-pill {
  background: var(--surface-raised);
  border-color: var(--border);
  color: var(--danger);
}

.rec-status-pill.paused {
  color: var(--nav-warning);
}

.hud-light .rec-status-pill.paused {
  color: var(--warning);
}

.rec-badge {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  color: var(--nav-danger);
}

.hud-light .rec-badge {
  color: var(--danger);
}

.rec-badge.paused {
  color: var(--nav-warning);
}

.hud-light .rec-badge.paused {
  color: var(--warning);
}

.rec-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: currentColor;
  animation: rec-blink 1.4s ease-in-out infinite;
}

.paused .rec-dot {
  animation: none;
}

@keyframes rec-blink {
  0%,
  100% {
    opacity: 1;
  }
  50% {
    opacity: 0.3;
  }
}

.rec-sep {
  opacity: 0.45;
}

.controls-row {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.ctrl-btn {
  flex: 1;
  min-width: 0;
  min-height: 40px;
  padding: 0 12px;
  border-radius: var(--radius-control);
  border: 1px solid var(--nav-border);
  background: var(--nav-raised);
  color: var(--nav-text);
  font-size: 13px;
  font-weight: 500;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
  white-space: nowrap;
}

.hud-light .ctrl-btn {
  border-color: var(--border);
  background: var(--surface-raised);
  color: var(--text);
}

.ctrl-accent {
  background: var(--nav-accent-soft);
  border-color: rgba(79, 179, 132, 0.32);
  color: var(--nav-accent);
}

.hud-light .ctrl-accent {
  background: var(--accent);
  border-color: var(--accent);
  color: var(--accent-text);
}

.ctrl-danger {
  color: var(--nav-danger);
  border-color: rgba(224, 97, 85, 0.3);
}

.hud-light .ctrl-danger {
  color: var(--danger);
  background: var(--danger-soft);
  border-color: rgba(184, 50, 39, 0.22);
}

.speed-group {
  display: inline-flex;
  border-radius: var(--radius-control);
  border: 1px solid var(--nav-border);
  overflow: hidden;
}

.hud-light .speed-group {
  border-color: var(--border);
}

.speed-btn {
  min-width: 40px;
  height: 40px;
  border: none;
  background: var(--nav-raised);
  color: var(--nav-muted);
  font-size: 13px;
  font-weight: 500;
}

.hud-light .speed-btn {
  background: var(--surface-raised);
  color: var(--text-secondary);
}

.speed-btn.active {
  background: var(--nav-accent);
  color: var(--nav-bg);
}

.hud-light .speed-btn.active {
  background: var(--accent);
  color: var(--accent-text);
}
</style>
