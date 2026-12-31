import dayjs from 'dayjs'
import 'dayjs/locale/fr'
import relativeTime from 'dayjs/plugin/relativeTime'
import type { AvoidReasonCategory, MemberRole, TransportMode, TripStatus, TripTheme } from '@/types'

dayjs.locale('fr')
dayjs.extend(relativeTime)

export { dayjs }

export function formatDistance(meters: number | undefined | null): string {
  if (meters == null || Number.isNaN(meters)) return '—'
  const safe = Math.max(0, meters)
  if (safe < 100) {
    const rounded10 = Math.round(safe / 10) * 10
    return `${rounded10} m`
  }
  if (safe < 1000) {
    const rounded100 = Math.round(safe / 100) * 100
    if (rounded100 < 1000) {
      return `${rounded100} m`
    }
    return '1,0 km'
  }
  const km = safe / 1000
  if (km < 9.95) return `${km.toFixed(1).replace('.', ',')} km`
  return `${Math.round(km)} km`
}

export function formatDuration(seconds: number | undefined | null): string {
  if (seconds == null || Number.isNaN(seconds)) return '—'
  const totalMinutes = Math.max(1, Math.round(seconds / 60))
  const hours = Math.floor(totalMinutes / 60)
  const minutes = totalMinutes % 60
  if (hours === 0) return `${minutes} min`
  if (minutes === 0) return `${hours} h`
  return `${hours} h ${minutes.toString().padStart(2, '0')}`
}

export function formatDurationMinutes(minutes: number | undefined | null): string {
  if (minutes == null || Number.isNaN(minutes)) return '—'
  return formatDuration(minutes * 60)
}

export function formatDate(iso: string | null | undefined, pattern = 'D MMM YYYY'): string {
  if (!iso) return '—'
  return dayjs(iso).format(pattern)
}

export function formatDateTime(iso: string | null | undefined): string {
  if (!iso) return '—'
  return dayjs(iso).format('D MMM YYYY à HH:mm')
}

export function formatEta(secondsRemaining: number): string {
  return dayjs().add(Math.max(0, secondsRemaining), 'second').format('HH:mm')
}

export function formatCoords(lat: number, lng: number): string {
  return `${lat.toFixed(5)}, ${lng.toFixed(5)}`
}

export function formatTransportMode(mode: TransportMode): string {
  switch (mode) {
    case 'car':
      return 'Voiture'
    case 'motorcycle':
      return 'Moto'
    case 'bike':
      return 'Vélo'
  }
}

export function formatMaxPassengers(mode: TransportMode, maxPassengers: number | null): string {
  if (mode === 'bike' || maxPassengers == null) return 'Illimité'
  if (mode === 'motorcycle') return '2 pers. max'
  return `${maxPassengers} ${maxPassengers > 1 ? 'pers.' : 'pers.'} max`
}

export function formatTripStatus(status: TripStatus): string {
  switch (status) {
    case 'planned':
      return 'Planifié'
    case 'in_progress':
      return 'En cours'
    case 'completed':
      return 'Terminé'
    case 'cancelled':
      return 'Annulé'
  }
}

export function formatMemberRole(role: MemberRole): string {
  return role === 'traveler' ? 'Voyageur' : 'Lecteur'
}

export const AVOID_REASON_LABELS: Record<AvoidReasonCategory, string> = {
  danger: 'Danger',
  roadworks: 'Travaux',
  weather: 'Météo',
  traffic: 'Circulation',
  other: 'Autre',
}

export const AVOID_REASON_COLORS: Record<AvoidReasonCategory, string> = {
  danger: '#b83227',
  roadworks: '#9a6311',
  weather: '#2d5a7b',
  traffic: '#a84d1a',
  other: '#5e554a',
}

export const TRIP_THEMES: { value: TripTheme; label: string }[] = [
  { value: 'forest', label: 'Forêt' },
  { value: 'countryside', label: 'Campagne' },
  { value: 'big_cities', label: 'Grandes villes' },
  { value: 'small_towns', label: 'Petites villes' },
  { value: 'villages', label: 'Villages' },
  { value: 'sea', label: 'Mer' },
  { value: 'mountains', label: 'Reliefs' },
  { value: 'heritage', label: 'Patrimoine' },
  { value: 'lakes_rivers', label: 'Lacs & rivières' },
]

export const TRIP_THEME_LABELS: Record<TripTheme, string> = {
  forest: 'Forêt',
  countryside: 'Campagne',
  big_cities: 'Grandes villes',
  small_towns: 'Petites villes',
  villages: 'Villages',
  sea: 'Mer',
  mountains: 'Reliefs',
  heritage: 'Patrimoine',
  lakes_rivers: 'Lacs & rivières',
}

export function formatTripTheme(theme: string): string {
  return TRIP_THEME_LABELS[theme as TripTheme] ?? theme
}

export const STOP_CATEGORY_LABELS: Record<string, string> = {
  viewpoint: 'Panorama',
  castle: 'Château',
  waterfall: 'Cascade',
  village: 'Village',
  town: 'Petite ville',
  city: 'Grande ville',
  monument: 'Monument',
  col: 'Col',
  mountain_pass: 'Col',
  lake: 'Lac',
  spring: 'Source',
  church: 'Patrimoine religieux',
  abbey: 'Abbaye',
  cathedral: 'Cathédrale',
  memorial: 'Mémorial',
  museum: 'Musée',
  nature: 'Site naturel',
  nature_reserve: 'Réserve naturelle',
  forest: 'Forêt',
  park: 'Parc',
  mountain: 'Sommet',
  peak: 'Sommet',
  ridge: 'Crête',
  saddle: 'Col',
  volcano: 'Volcan',
  gorge: 'Gorges',
  ruins: 'Ruines',
  manor: 'Manoir',
  fort: 'Fort',
  archaeological_site: 'Site archéologique',
  bridge: 'Pont',
  beach: 'Plage',
  cliff: 'Falaises',
  cape: 'Cap',
  bay: 'Baie',
  lighthouse: 'Phare',
  marina: 'Port',
  cave: 'Grotte',
  cave_entrance: 'Grotte',
  attraction: 'Attraction',
  custom: 'Étape personnalisée',
  other: 'Étape',
}

export function formatStopCategory(category: string | undefined): string {
  if (!category) return 'Étape'
  return STOP_CATEGORY_LABELS[category.toLowerCase()] ?? category
}
