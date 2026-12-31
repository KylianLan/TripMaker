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

const props = withDefaults(
  defineProps<{
    dark?: boolean
    is3d?: boolean
    bearing?: number
    isGuiding?: boolean
    showRecenter?: boolean
    isOffline?: boolean
    destinationLabel?: string | null
  }>(),
  {
    dark: true,
    is3d: true,
    bearing: 0,
    isGuiding: false,
    showRecenter: false,
    isOffline: false,
    destinationLabel: null,
  },
)

const emit = defineEmits<{
  back: []
  toggle3d: []
  resetNorth: []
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
  <!-- Top HUD -->
  <header class="live-top" :class="{ 'live-light': !dark }">
    <div v-if="isGuiding" class="guiding-stack">
      <div class="maneuver-card" :class="{ 'has-lanes': nav.activeLanes.length >= 2 }">
        <div class="maneuver-icon">
          <ManeuverIcon :type="nav.currentManeuver?.type" :size="28" />
        </div>
        <div class="maneuver-body">
          <div class="maneuver-dist mono">
            {{ formatDistance(nav.distanceToNextManeuver) }}
          </div>
          <div class="maneuver-instruction">
            {{
              nav.currentManeuver?.instruction ||
              nav.currentManeuver?.street_names?.join(', ') ||
              'Suivez l’itinéraire'
            }}
          </div>
        </div>
        <button
          type="button"
          class="hud-square-btn"
          aria-label="Quitter l’itinéraire"
          title="Quitter l’itinéraire"
          @click="emit('exitRoute')"
        >
          <X :size="18" :stroke-width="1.75" />
        </button>
      </div>

      <LaneGuidanceBar
        v-if="nav.activeLanes.length >= 2"
        :lanes="nav.activeLanes"
        :dark="dark"
      />

      <div v-if="nav.offRoute || nav.rerouting" class="hud-alert">
        {{ nav.rerouting ? 'Recalcul de l’itinéraire…' : 'Hors itinéraire — recalcul' }}
      </div>

      <div class="tool-strip">
        <button
          type="button"
          class="tool-pill"
          aria-label="Retour au menu"
          title="Retour"
          @click="emit('back')"
        >
          <ArrowLeft :size="16" :stroke-width="1.75" />
        </button>
        <div class="tool-spacer" />
        <button
          type="button"
          class="tool-pill"
          :class="{ muted: !settings.voiceEnabled }"
          :aria-label="settings.voiceEnabled ? 'Couper la voix' : 'Activer la voix'"
          @click="settings.setVoiceEnabled(!settings.voiceEnabled)"
        >
          <Volume2 v-if="settings.voiceEnabled" :size="16" :stroke-width="1.75" />
          <VolumeX v-else :size="16" :stroke-width="1.75" />
        </button>
        <button
          type="button"
          class="tool-pill mono"
          :aria-label="is3d ? 'Passer en vue 2D' : 'Passer en vue 3D'"
          @click="emit('toggle3d')"
        >
          {{ is3d ? '3D' : '2D' }}
        </button>
        <button
          type="button"
          class="tool-pill compass-pill"
          aria-label="Orienter vers le nord"
          title="Nord en haut"
          @click="emit('resetNorth')"
        >
          <svg
            width="20"
            height="20"
            viewBox="0 0 24 24"
            class="compass-needle"
            :style="{ transform: `rotate(${-bearing}deg)` }"
            aria-hidden="true"
          >
            <polygon points="12,3 15.5,12 12,10.5 8.5,12" fill="#ef4444" />
            <polygon points="12,21 15.5,12 12,13.5 8.5,12" :fill="dark ? '#c4bcb0' : '#5e554a'" />
          </svg>
        </button>
      </div>
    </div>

    <div v-else class="roam-top-row">
      <button
        type="button"
        class="roam-icon-btn"
        aria-label="Retour"
        title="Retour"
        @click="emit('back')"
      >
        <ArrowLeft :size="18" :stroke-width="1.75" />
      </button>

      <button type="button" class="search-trigger" @click="emit('openRoute')">
        <Search :size="16" :stroke-width="1.75" class="search-icon" />
        <span class="search-label">
          {{ destinationLabel || 'Choisir un itinéraire…' }}
        </span>
      </button>

      <button
        type="button"
        class="roam-icon-btn mode-pill mono"
        :class="{ active: is3d }"
        :aria-label="is3d ? 'Passer en vue 2D' : 'Passer en vue 3D'"
        @click="emit('toggle3d')"
      >
        {{ is3d ? '3D' : '2D' }}
      </button>

      <button
        type="button"
        class="roam-icon-btn compass-btn"
        aria-label="Orienter vers le nord"
        title="Nord en haut"
        @click="emit('resetNorth')"
      >
        <svg
          width="22"
          height="22"
          viewBox="0 0 24 24"
          class="compass-needle"
          :style="{ transform: `rotate(${-bearing}deg)` }"
          aria-hidden="true"
        >
          <polygon points="12,3 15.5,12 12,10.5 8.5,12" fill="#ef4444" />
          <polygon points="12,21 15.5,12 12,13.5 8.5,12" :fill="dark ? '#d1d5db' : '#5e554a'" />
        </svg>
      </button>
    </div>

    <div v-if="isOffline || live.totalPendingSync > 0" class="status-pills">
      <span v-if="isOffline" class="status-pill is-offline">
        <WifiOff :size="13" :stroke-width="2" />
        Hors-ligne — trace enregistrée localement
      </span>
      <span v-else-if="live.totalPendingSync > 0" class="status-pill is-sync mono">
        {{ live.totalPendingSync }} élément(s) en attente de synchro
      </span>
    </div>
  </header>

  <!-- Bottom Telemetry & Actions HUD -->
  <footer class="live-bottom" :class="{ 'live-light': !dark }">
    <div class="floating-row">
      <div class="speed-cluster" aria-label="Vitesse actuelle et limitation">
        <div
          v-if="nav.speedLimitKmh !== null"
          class="speed-limit-sign mono"
          :aria-label="`Limitation ${nav.speedLimitKmh} km/h`"
        >
          {{ nav.speedLimitKmh }}
        </div>
        <div
          class="speed-gauge"
          :class="{
            'is-over':
              nav.speedLimitKmh !== null && nav.currentSpeedKmh > nav.speedLimitKmh + 3,
          }"
        >
          <span class="speed-val mono">{{ nav.currentSpeedKmh }}</span>
          <span class="speed-unit">km/h</span>
        </div>
      </div>

      <Transition name="fade-up">
        <button
          v-if="showRecenter"
          type="button"
          class="recenter-pill"
          @click="emit('recenter')"
        >
          <LocateFixed :size="16" :stroke-width="1.75" />
          <span>Recentrer</span>
        </button>
      </Transition>
    </div>

    <div class="dock">
      <!-- Live recording telemetry strip -->
      <div v-if="isRecordingActive" class="rec-strip">
        <div class="rec-badge" :class="{ paused: live.status === 'paused' }">
          <span class="rec-dot" aria-hidden="true" />
          <span>{{ live.status === 'paused' ? 'PAUSE' : 'REC' }}</span>
        </div>
        <span class="rec-metric mono">{{ formattedTimer }}</span>
        <span class="rec-sep">·</span>
        <span class="rec-metric mono">{{ formatDistance(live.distanceMeters) }}</span>
        <span class="rec-sep">·</span>
        <span class="rec-metric mono">{{ live.averageSpeedKmh }} km/h</span>
      </div>

      <!-- Guiding ETA strip -->
      <div v-if="isGuiding" class="guide-strip">
        <div class="guide-stats">
          <span class="guide-val mono">{{ formatDistance(nav.remainingDistanceMeters) }}</span>
          <span class="guide-sep">·</span>
          <span class="guide-val mono">{{ formatDuration(nav.remainingDurationSeconds) }}</span>
          <span class="guide-sep">·</span>
          <span class="guide-eta mono">arr. {{ formatEta(nav.remainingDurationSeconds) }}</span>
        </div>
        <div v-if="nav.isSimulating" class="sim-inline">
          <button
            type="button"
            class="sim-chip"
            :aria-label="nav.isPaused ? 'Reprendre simulation' : 'Pause simulation'"
            @click="emit('toggleSimPause')"
          >
            <Play v-if="nav.isPaused" :size="13" :stroke-width="2" />
            <Pause v-else :size="13" :stroke-width="2" />
          </button>
          <button
            v-for="sp in speeds"
            :key="sp"
            type="button"
            class="sim-chip mono"
            :class="{ active: nav.simulationSpeed === sp }"
            @click="emit('setSimSpeed', sp)"
          >
            {{ sp }}x
          </button>
        </div>
        <button
          v-else
          type="button"
          class="sim-launch-chip"
          @click="emit('startSim')"
        >
          <Play :size="12" :stroke-width="2" />
          Simuler
        </button>
      </div>

      <!-- Primary tactile actions -->
      <div class="actions-row">
        <template v-if="!isRecordingActive">
          <button
            type="button"
            class="dock-btn dock-rec"
            @click="emit('startRecord')"
          >
            <Circle :size="16" :stroke-width="2" fill="currentColor" />
            <span>Enregistrer</span>
          </button>
        </template>
        <template v-else>
          <button
            type="button"
            class="dock-btn"
            @click="live.status === 'recording' ? emit('pauseRecord') : emit('resumeRecord')"
          >
            <Pause v-if="live.status === 'recording'" :size="16" :stroke-width="1.75" />
            <Play v-else :size="16" :stroke-width="1.75" />
            <span>{{ live.status === 'recording' ? 'Pause' : 'Reprendre' }}</span>
          </button>
          <button
            type="button"
            class="dock-btn dock-stop"
            @click="emit('stopRecord')"
          >
            <Square :size="15" :stroke-width="2" fill="currentColor" />
            <span>Stop</span>
          </button>
        </template>

        <button
          type="button"
          class="dock-btn"
          :class="{ 'dock-accent': isGuiding }"
          @click="emit('openRoute')"
        >
          <Navigation v-if="isGuiding" :size="16" :stroke-width="1.75" />
          <Route v-else :size="16" :stroke-width="1.75" />
          <span>Itinéraire</span>
        </button>

        <button
          type="button"
          class="dock-btn dock-report"
          aria-label="Signaler sur la route"
          @click="emit('openReport')"
        >
          <AlertTriangle :size="16" :stroke-width="1.75" />
          <span>Signaler</span>
        </button>
      </div>
    </div>
  </footer>
</template>

<style scoped>
.live-top {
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

.roam-top-row {
  max-width: 680px;
  width: 100%;
  margin: 0 auto;
  display: flex;
  align-items: center;
  gap: 8px;
  pointer-events: auto;
}

.roam-icon-btn {
  width: 44px;
  height: 44px;
  flex-shrink: 0;
  border-radius: 12px;
  border: 1px solid rgba(94, 252, 193, 0.22);
  background: rgba(14, 20, 18, 0.88);
  backdrop-filter: blur(10px);
  color: #f3f7f5;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  box-shadow: 0 6px 18px rgba(0, 0, 0, 0.34);
  font-size: 13px;
  font-weight: 700;
}

.roam-icon-btn.active {
  border-color: rgba(0, 229, 153, 0.65);
  color: #5efcc1;
}

.live-light .roam-icon-btn {
  background: rgba(253, 251, 247, 0.94);
  border-color: var(--border-strong);
  color: var(--text);
  box-shadow: var(--shadow-hud-light);
}

.live-light .roam-icon-btn.active {
  background: var(--accent-soft);
  border-color: var(--accent);
  color: var(--accent);
}

.search-trigger {
  flex: 1;
  min-width: 0;
  height: 44px;
  padding: 0 14px;
  border-radius: 12px;
  border: 1px solid rgba(94, 252, 193, 0.22);
  background: rgba(14, 20, 18, 0.88);
  backdrop-filter: blur(10px);
  color: #f3f7f5;
  display: flex;
  align-items: center;
  gap: 10px;
  text-align: left;
  box-shadow: 0 6px 18px rgba(0, 0, 0, 0.34);
}

.live-light .search-trigger {
  background: rgba(253, 251, 247, 0.94);
  border-color: var(--border-strong);
  color: var(--text);
  box-shadow: var(--shadow-hud-light);
}

.search-icon {
  color: #5efcc1;
  flex-shrink: 0;
}

.live-light .search-icon {
  color: var(--accent);
}

.search-label {
  font-size: 14px;
  font-weight: 500;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  opacity: 0.92;
}

.compass-needle {
  transition: transform 120ms linear;
}

/* Guiding top stack */
.guiding-stack {
  max-width: 680px;
  width: 100%;
  margin: 0 auto;
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.maneuver-card {
  pointer-events: auto;
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 12px 14px;
  border-radius: var(--radius-panel);
  background: #0d2a23;
  border: 1px solid rgba(56, 189, 248, 0.42);
  color: #f4f7f5;
  box-shadow: 0 8px 24px rgba(0, 0, 0, 0.42);
}

.maneuver-card.has-lanes {
  border-radius: var(--radius-panel) var(--radius-panel) 0 0;
  box-shadow: none;
}

.live-light .maneuver-card {
  background: #0369a1;
  border-color: rgba(255, 255, 255, 0.25);
  box-shadow: var(--shadow-hud-light);
}

.maneuver-icon {
  width: 44px;
  height: 44px;
  border-radius: 10px;
  background: rgba(255, 255, 255, 0.14);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}

.maneuver-body {
  flex: 1;
  min-width: 0;
}

.maneuver-dist {
  font-size: 24px;
  font-weight: 600;
  line-height: 1.08;
}

.maneuver-instruction {
  font-size: 13px;
  font-weight: 500;
  opacity: 0.92;
  line-height: 1.3;
}

.hud-square-btn {
  width: 38px;
  height: 38px;
  border-radius: 10px;
  border: none;
  background: rgba(255, 255, 255, 0.15);
  color: #ffffff;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}

.hud-alert {
  pointer-events: auto;
  padding: 7px 12px;
  border-radius: 10px;
  background: #f59e0b;
  color: #12110f;
  font-size: 12px;
  font-weight: 700;
  text-align: center;
}

.tool-strip {
  pointer-events: auto;
  display: flex;
  align-items: center;
  gap: 8px;
}

.tool-spacer {
  flex: 1;
}

.tool-pill {
  height: 36px;
  min-width: 36px;
  padding: 0 10px;
  border-radius: 10px;
  border: 1px solid rgba(94, 252, 193, 0.2);
  background: rgba(14, 20, 18, 0.84);
  backdrop-filter: blur(8px);
  color: #f3f7f5;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  font-size: 12px;
  font-weight: 700;
}

.tool-pill.muted {
  color: #9ca3af;
}

.live-light .tool-pill {
  background: rgba(253, 251, 247, 0.94);
  border-color: var(--border-strong);
  color: var(--text);
}

.status-pills {
  max-width: 680px;
  width: 100%;
  margin: 0 auto;
  display: flex;
  justify-content: center;
}

.status-pill {
  pointer-events: auto;
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 5px 10px;
  border-radius: 999px;
  font-size: 11px;
  font-weight: 600;
}

.status-pill.is-offline {
  background: rgba(217, 119, 6, 0.92);
  color: #111827;
}

.status-pill.is-sync {
  background: rgba(14, 20, 18, 0.88);
  border: 1px solid rgba(94, 252, 193, 0.35);
  color: #5efcc1;
}

/* Bottom HUD */
.live-bottom {
  position: absolute;
  left: 0;
  right: 0;
  bottom: 0;
  z-index: 20;
  padding: 0 12px calc(12px + var(--safe-bottom));
  pointer-events: none;
}

.floating-row {
  max-width: 680px;
  width: 100%;
  margin: 0 auto 10px;
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 12px;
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
  border: 4px solid #dc2626;
  color: #111827;
  font-size: 16px;
  font-weight: 700;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  box-shadow: 0 6px 18px rgba(0, 0, 0, 0.36);
}

.speed-gauge {
  min-width: 60px;
  height: 54px;
  padding: 0 12px;
  border-radius: 14px;
  background: rgba(14, 20, 18, 0.92);
  border: 1px solid rgba(94, 252, 193, 0.32);
  color: #f4f7f5;
  display: inline-flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  box-shadow: 0 6px 18px rgba(0, 0, 0, 0.4);
}

.live-light .speed-gauge {
  background: rgba(253, 251, 247, 0.95);
  border-color: var(--border-strong);
  color: var(--text);
  box-shadow: var(--shadow-hud-light);
}

.speed-gauge.is-over {
  background: #991b1b;
  border-color: #ef4444;
  color: #ffffff;
}

.speed-val {
  font-size: 22px;
  font-weight: 700;
  line-height: 1;
}

.speed-unit {
  font-size: 10px;
  font-weight: 600;
  opacity: 0.72;
}

.recenter-pill {
  pointer-events: auto;
  height: 40px;
  padding: 0 14px;
  border-radius: 999px;
  border: 1px solid rgba(0, 229, 153, 0.55);
  background: rgba(14, 20, 18, 0.9);
  color: #5efcc1;
  font-size: 13px;
  font-weight: 600;
  display: inline-flex;
  align-items: center;
  gap: 8px;
  box-shadow: 0 6px 18px rgba(0, 0, 0, 0.35);
}

.live-light .recenter-pill {
  background: rgba(253, 251, 247, 0.95);
  border-color: var(--accent);
  color: var(--accent);
}

.dock {
  pointer-events: auto;
  max-width: 680px;
  width: 100%;
  margin: 0 auto;
  padding: 10px;
  border-radius: 18px;
  background: rgba(14, 20, 18, 0.92);
  backdrop-filter: blur(12px);
  border: 1px solid rgba(94, 252, 193, 0.2);
  box-shadow: 0 10px 30px rgba(0, 0, 0, 0.44);
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.live-light .dock {
  background: rgba(253, 251, 247, 0.96);
  border-color: var(--border-strong);
  box-shadow: var(--shadow-hud-light);
}

.rec-strip {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 6px 10px;
  border-radius: 10px;
  background: rgba(0, 229, 153, 0.1);
  border: 1px solid rgba(0, 229, 153, 0.24);
  color: #f3f7f5;
  font-size: 13px;
  font-weight: 600;
}

.live-light .rec-strip {
  background: var(--accent-soft);
  border-color: rgba(31, 92, 67, 0.2);
  color: var(--text);
}

.rec-badge {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  font-size: 11px;
  font-weight: 700;
  color: #f87171;
}

.rec-badge.paused {
  color: #fbbf24;
}

.rec-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: currentColor;
  animation: rec-blink 1.4s ease-in-out infinite;
}

.rec-badge.paused .rec-dot {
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

.rec-sep,
.guide-sep {
  opacity: 0.45;
}

.guide-strip {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 4px 6px;
  color: #e5e7eb;
  font-size: 13px;
}

.live-light .guide-strip {
  color: var(--text);
}

.guide-stats {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
}

.guide-val {
  font-weight: 600;
}

.guide-eta {
  color: #5efcc1;
  font-weight: 600;
}

.live-light .guide-eta {
  color: var(--accent);
}

.sim-inline {
  display: inline-flex;
  align-items: center;
  gap: 4px;
}

.sim-chip,
.sim-launch-chip {
  height: 28px;
  padding: 0 8px;
  border-radius: 8px;
  border: 1px solid rgba(255, 255, 255, 0.16);
  background: rgba(255, 255, 255, 0.08);
  color: #f3f7f5;
  font-size: 11px;
  font-weight: 600;
  display: inline-flex;
  align-items: center;
  gap: 4px;
}

.sim-chip.active {
  background: #38bdf8;
  border-color: #38bdf8;
  color: #08121a;
}

.live-light .sim-chip,
.live-light .sim-launch-chip {
  border-color: var(--border-strong);
  background: var(--surface-raised);
  color: var(--text);
}

.actions-row {
  display: flex;
  align-items: center;
  gap: 8px;
}

.dock-btn {
  flex: 1;
  min-width: 0;
  height: 44px;
  padding: 0 10px;
  border-radius: 12px;
  border: 1px solid rgba(255, 255, 255, 0.14);
  background: rgba(255, 255, 255, 0.08);
  color: #f3f7f5;
  font-size: 13px;
  font-weight: 600;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  white-space: nowrap;
}

.live-light .dock-btn {
  border-color: var(--border-strong);
  background: var(--surface-raised);
  color: var(--text);
}

.dock-rec {
  background: #00e599;
  border-color: #00e599;
  color: #062116;
}

.live-light .dock-rec {
  background: var(--accent);
  border-color: var(--accent);
  color: #fdfbf7;
}

.dock-stop {
  background: rgba(220, 38, 38, 0.22);
  border-color: rgba(239, 68, 68, 0.45);
  color: #fca5a5;
}

.live-light .dock-stop {
  background: var(--danger-soft);
  border-color: rgba(184, 50, 39, 0.28);
  color: var(--danger);
}

.dock-accent {
  background: rgba(56, 189, 248, 0.2);
  border-color: rgba(56, 189, 248, 0.5);
  color: #7dd3fc;
}

.live-light .dock-accent {
  background: #e0f2fe;
  border-color: #0284c7;
  color: #0369a1;
}

.dock-report {
  border-color: rgba(245, 158, 11, 0.42);
  color: #fcd34d;
}

.live-light .dock-report {
  background: var(--warning-soft);
  border-color: rgba(154, 99, 17, 0.3);
  color: var(--warning);
}

.fade-up-enter-active,
.fade-up-leave-active {
  transition: opacity 180ms var(--ease), transform 180ms var(--ease);
}

.fade-up-enter-from,
.fade-up-leave-to {
  opacity: 0;
  transform: translateY(8px);
}
</style>
