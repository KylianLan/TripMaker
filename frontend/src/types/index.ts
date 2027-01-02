export type TransportMode = 'car' | 'motorcycle' | 'bike'
export type LlmProvider = 'ollama' | 'gemini' | 'grok' | 'groq' | 'openai' | 'custom'
export type TripTheme =
  | 'forest'
  | 'countryside'
  | 'big_cities'
  | 'small_towns'
  | 'villages'
  | 'sea'
  | 'mountains'
  | 'heritage'
  | 'lakes_rivers'

export type TripStatus = 'planned' | 'in_progress' | 'completed' | 'cancelled'

export type TripSource = 'generated' | 'live_recorded'

export type MemberRole = 'viewer' | 'traveler'

export type MemberStatus = 'pending' | 'accepted' | 'declined' | 'revoked' | 'left'

export type FriendshipStatus = 'pending' | 'accepted' | 'declined'

export type AvoidReasonCategory = 'danger' | 'roadworks' | 'weather' | 'traffic' | 'other'

export type GenerationJobStatus =
  | 'queued'
  | 'fetching_pois'
  | 'llm_selecting'
  | 'routing'
  | 'completed'
  | 'failed'

export interface User {
  id: number
  name: string
  email: string
  email_verified?: boolean
  email_verified_at?: string | null
  default_car_capacity: number
  google_id?: string | null
  google_linked?: boolean
  llm_provider?: LlmProvider
  llm_model?: string | null
  llm_base_url?: string | null
  has_llm_api_key?: boolean
  llm_api_key_hint?: string | null
  last_login_at?: string | null
  created_at?: string
}

export interface AuthConfig {
  google_enabled: boolean
  google_client_id?: string | null
}

export interface LoginPayload {
  email: string
  password: string
  device_name: string
}

export interface RegisterPayload {
  name: string
  email: string
  password: string
  default_car_capacity: number
}

export interface AuthResponse {
  token: string
  user: User
}

export interface RegisterResponse {
  message: string
  user: User
}

export interface GeoPlace {
  label: string
  latitude: number
  longitude: number
  city?: string | null
  region?: string | null
  country?: string | null
}

export interface GeoJsonPolygon {
  type: 'Polygon'
  coordinates: number[][][]
}

export interface GeoJsonLineString {
  type: 'LineString'
  coordinates: number[][]
}

export interface AvoidZoneInput {
  label?: string | null
  reason_category: AvoidReasonCategory
  reason_details?: string | null
  polygon_geojson: GeoJsonPolygon
}

export interface AvoidZone {
  id: number
  trip_id: number
  created_by?: number | null
  created_by_name?: string | null
  label?: string | null
  reason_category: AvoidReasonCategory
  reason_details?: string | null
  polygon_geojson: GeoJsonPolygon
  created_at?: string
  updated_at?: string
}

export interface TripStop {
  id: number
  trip_id?: number
  poi_id?: number | null
  position: number
  name: string
  category: string
  latitude: number
  longitude: number
  ai_story?: string | null
  suggested_duration_minutes: number
  distance_from_prev_meters?: number
  duration_from_prev_seconds?: number
  image_url?: string | null
  wikipedia_url?: string | null
}

export interface ExternalGpsLinks {
  gpx_download_url?: string | null
  google_maps_url?: string | null
  waze_url?: string | null
  osmand_url?: string | null
  apple_maps_url?: string | null
  geo_uri?: string | null
}

export interface TripMember {
  trip_id?: number
  user_id: number
  name: string
  email?: string
  invited_by?: number
  role: MemberRole
  status: MemberStatus
  responded_at?: string | null
  created_at?: string
}

export interface TripSummary {
  id: number
  creator_id?: number
  creator_name?: string | null
  title: string
  summary?: string | null
  transport_mode: TransportMode
  themes?: TripTheme[]
  avoid_highways?: boolean
  avoid_tolls?: boolean
  max_passengers: number | null
  start_label?: string
  start_lat?: number
  start_lng?: number
  end_label?: string
  end_lat?: number
  end_lng?: number
  total_distance_meters: number
  total_duration_seconds: number
  status: TripStatus
  source?: TripSource
  scheduled_end_at?: string | null
  completed_at?: string | null
  cover_image_url?: string | null
  stops_count?: number
  members_count?: number
  is_owner?: boolean
  my_role?: 'owner' | MemberRole | null
  my_member_status?: MemberStatus | null
  user_role?: 'creator' | MemberRole | null
  member_status?: MemberStatus | null
  created_at?: string
  updated_at?: string
  deleted_at?: string | null
}

export interface TripDetail extends TripSummary {
  creator?: FriendUser
  start?: GeoPlace
  end?: GeoPlace
  max_distance_meters?: number
  max_duration_seconds?: number | null
  bbox?: [number, number, number, number] | null
  bbox_json?: [number, number, number, number] | null
  route_geojson?: GeoJsonLineString | string | null
  valhalla_response?: ValhallaResponse | string | null
  llm_model_used?: string | null
  stops: TripStop[]
  avoid_zones?: AvoidZone[]
  members?: TripMember[]
  external_gps_links?: ExternalGpsLinks
}

export interface GenerateTripPayload {
  transport_mode: TransportMode
  car_capacity?: number | null
  start: {
    label: string
    latitude: number
    longitude: number
  }
  end: {
    label: string
    latitude: number
    longitude: number
  }
  max_distance_km?: number | null
  max_duration_minutes?: number | null
  scheduled_end_at?: string | null
  avoid_zones?: AvoidZoneInput[]
  themes?: TripTheme[]
  avoid_highways?: boolean
  avoid_tolls?: boolean
  custom_stops?: GeoPlace[]
}

export interface GenerationJob {
  id: string
  job_id?: string
  status: GenerationJobStatus
  progress?: number
  message?: string | null
  trip_id?: number | null
  error_message?: string | null
}

export interface GenerationJobItem {
  job_id: string
  status: GenerationJobStatus
  message: string
  progress: number
  trip_id?: number | null
  error_message?: string | null
  transport_mode: TransportMode
  themes?: TripTheme[]
  avoid_highways?: boolean
  avoid_tolls?: boolean
  start_label: string
  end_label: string
  max_distance_km?: number | null
  max_duration_minutes?: number | null
  request_payload: Partial<GenerateTripPayload> & Record<string, unknown>
  created_at: string
  started_at?: string | null
  completed_at?: string | null
}

export interface GenerationSseEvent {
  status: GenerationJobStatus
  message?: string
  progress?: number
  trip_id?: number
  error?: string
}

export interface FriendUser {
  id: number
  name: string
  email: string
}

export interface FriendEntry {
  id: number
  user: FriendUser
  status: FriendshipStatus
  direction?: 'incoming' | 'outgoing'
  created_at?: string
  responded_at?: string | null
}

export interface FriendsOverview {
  accepted: FriendEntry[]
  incoming: FriendEntry[]
  outgoing: FriendEntry[]
}

export interface PendingTripInvitation {
  trip_id: number
  trip_title: string
  trip_summary?: string | null
  transport_mode: TransportMode
  total_distance_meters: number
  total_duration_seconds: number
  max_passengers: number | null
  invited_by_id?: number
  invited_by_name: string
  role: MemberRole
  status: MemberStatus
  created_at?: string
}

export interface ValhallaManeuver {
  type: number
  instruction: string
  verbal_pre_transition_instruction?: string
  verbal_post_transition_instruction?: string
  verbal_transition_alert_instruction?: string
  street_names?: string[]
  time: number
  length: number // km in Valhalla default units
  begin_shape_index: number
  end_shape_index: number
  roundabout_exit_count?: number
}

export type LaneDirection =
  | 'left'
  | 'slight_left'
  | 'straight'
  | 'slight_right'
  | 'right'
  | 'uturn_left'
  | 'uturn_right'

export interface LaneGuidanceItem {
  directions: LaneDirection[]
  activeDirection: LaneDirection | null
  active: boolean
}

export interface ValhallaEdgeAttr {
  b: number
  e: number
  sl?: number | null
  sp?: number | null
  lc?: number | null
  tl?: unknown[] | null
}

export type TrafficControlKind = 'stop' | 'signal'

export interface ValhallaTrafficControl {
  k: TrafficControlKind
  lat: number
  lng: number
  i: number
}

export interface TrafficControlPoint {
  kind: TrafficControlKind
  latitude: number
  longitude: number
  legIndex: number
  globalShapeIndex: number
}

export interface ValhallaLeg {
  shape: string
  maneuvers: ValhallaManeuver[]
  tm_edge_attrs?: ValhallaEdgeAttr[]
  tm_traffic_controls?: ValhallaTrafficControl[]
  summary?: {
    length: number
    time: number
  }
}

export interface ValhallaResponse {
  trip?: {
    legs: ValhallaLeg[]
    summary?: {
      length: number
      time: number
      min_lat?: number
      min_lon?: number
      max_lat?: number
      max_lon?: number
    }
    units?: 'kilometers' | 'miles'
  }
}

export interface NavigationBundle {
  trip_id: number
  title: string
  transport_mode: TransportMode
  bbox?: [number, number, number, number] | null
  total_distance_meters: number
  total_duration_seconds: number
  valhalla_response: ValhallaResponse | string | null
  route_geojson?: GeoJsonLineString | string | null
  stops: TripStop[]
  avoid_zones?: AvoidZone[]
  pmtiles_url?: string | null
}

export interface PastRecapResponse {
  trips: TripSummary[]
  total_count: number
  total_distance_meters: number
  total_duration_seconds: number
}

export interface OfflineTripRecord {
  id: number
  json: string
  updated_at: string
  tiles_path: string | null
}

export interface ToastMessage {
  id: number
  message: string
  kind: 'info' | 'success' | 'warning' | 'danger'
}

export interface Coordinates {
  latitude: number
  longitude: number
  heading?: number | null
  speed?: number | null
  accuracy?: number | null
  timestamp?: number
}

export type LiveReportCategory = 'slowdown' | 'danger' | 'roadworks' | 'radar'

export interface LiveReport {
  id: number
  category: LiveReportCategory
  latitude: number
  longitude: number
  note?: string | null
  author_name: string
  is_mine: boolean
  created_at: string
  expires_at: string | null
}

export interface LiveReportCreatePayload {
  category: LiveReportCategory
  latitude: number
  longitude: number
  note?: string | null
  client_created_at?: string | null
}

export interface LiveRoutePayload {
  origin: { label: string; latitude: number; longitude: number }
  destination: { label: string; latitude: number; longitude: number }
  waypoints?: { label: string; latitude: number; longitude: number }[]
  transport_mode: TransportMode
  avoid_highways?: boolean
  avoid_tolls?: boolean
}

export interface LiveRouteResult {
  valhalla_response: ValhallaResponse
  route_geojson: GeoJsonLineString
  bbox?: [number, number, number, number] | null
  total_distance_meters: number
  total_duration_seconds: number
  stops: TripStop[]
}

export interface RecordedGpsPoint {
  lng: number
  lat: number
  ts: number
  speed?: number | null
}

export type LiveRecordingStatus = 'idle' | 'recording' | 'paused' | 'review'

export interface LiveRecordingSession {
  id: string
  status: LiveRecordingStatus
  startedAt: string
  activeDurationMs: number
  distanceMeters: number
  points: RecordedGpsPoint[]
  transportMode: TransportMode
  avoidHighways: boolean
  avoidTolls: boolean
  startLabel?: string | null
  endLabel?: string | null
  stops: GeoPlace[]
  valhallaResponse?: ValhallaResponse | null
}

export interface CreateTripFromRecordingPayload {
  title: string
  summary?: string | null
  transport_mode: TransportMode
  car_capacity?: number | null
  avoid_highways?: boolean
  avoid_tolls?: boolean
  status?: 'planned' | 'completed'
  coordinates: [number, number][]
  total_distance_meters?: number
  total_duration_seconds: number
  start_label?: string | null
  end_label?: string | null
  stops?: { label: string; latitude: number; longitude: number }[]
  valhalla_response?: ValhallaResponse | null
}
