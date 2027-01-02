# Spécifications — Mode "Carte live" (Live Map)

## 1. Objectif et positionnement

Le mode **Carte live** ajoute à TripMaker un écran de conduite et d'enregistrement inspiré à la fois d'une **minimap de jeu vidéo** (balade libre / exploration) et d'un **GPS communautaire type Waze** (calcul d'itinéraire, guidage *turn-by-turn*, signalements temps réel).

Il est accessible depuis le menu latéral principal ([AppLayout.vue](file:///home/kylian/Projects/TripMaker/frontend/src/layouts/AppLayout.vue)) via un nouveau bouton **« Carte live »** (route `/live`, `layout: 'nav'` ou plein écran avec accès rapide au menu/retour).

---

## 2. Décisions produit validées

| Sujet | Décision |
| :--- | :--- |
| **Écran par défaut** | Ouverture directe sur la carte plein écran en mode **minimap** (prête à rouler), avec un bouton discret pour démarrer un enregistrement et un accès rapide à la recherche d'itinéraire. |
| **Choix d'itinéraire** | Destination libre via Photon avec possibilité d'ajouter des **étapes intermédiaires** et des **options de routage** (éviter autoroutes / péages) dès la carte live. |
| **Devenir des trajets enregistrés** | À l'arrêt de l'enregistrement, l'utilisateur choisit de **sauvegarder le trajet comme un nouveau `Trip`** ou de **le jeter** (aucun stockage inutile pour les petits trajets). |
| **Déclenchement de l'enregistrement** | Démarrage/arrêt **manuel** avec **pause/reprise**. Lors du lancement d'un itinéraire, l'enregistrement est **proposé/activé automatiquement** (désactivable en 1 tap). |
| **Rendu minimap** | **Style très jeu vidéo** : palette et contraste forts, marqueur véhicule centré en bas, trace parcourue brillante derrière soi, boussole compacte et bascule **2D / 3D** (plus zoom adaptatif vitesse et mode nuit/tunnel auto). |
| **Signalements temps réel** | Inclut des signalements communautaires temps réel (`danger`, `roadworks`, `slowdown` / ralentissement, et `radar` permanent). |
| **Visibilité & expiration des signalements** | Visibles par **tous les utilisateurs de l'instance** (pas seulement les amis), avec **expiration automatique** selon le type (les radars sont **permanents** jusqu'à retrait manuel). |
| **Hors-ligne** | La trace GPS est **bufferisée localement** (SQLite sur Tauri / IndexedDB sur Web) pour éviter toute perte hors réseau, avec sauvegarde/synchronisation au retour de la connexion. Les signalements temps réel sont désactivés ou mis en file d'attente hors-ligne. |

---

## 3. Expérience utilisateur et sous-modes

### 3.1 Mode par défaut : Minimap « Balade libre »

- **Carte plein écran** réutilisant `TripMap.vue` (MapLibre GL JS + OpenFreeMap) avec une nouvelle variante de style `live-game` :
  - Palette contrastée (routes principales nettes, bâtiments/relief discrets, thème jour/nuit/tunnel automatique via `sunAndTunnel.ts`).
  - Caméra orientée dans le sens de la marche par défaut, marqueur véhicule positionné dans le tiers inférieur.
  - Bouton de bascule **2D / 3D** (inclinaison `pitch` ~0° vs ~55–60°) et boussole compacte (1 tap pour recentrer / passer nord en haut).
  - **Trace parcourue brillante** (couche GeoJSON `LineString` temps réel avec halo lumineux) qui se dessine derrière le véhicule dès que l'enregistrement est actif.
- **HUD minimal** :
  - Vitesse courante (`currentSpeedKmh`) + panneau de limitation si disponible (`speedLimitKmh`).
  - Compteur d'enregistrement compact quand actif : durée écoulée, distance parcourue, état (en cours / en pause).
  - Actions rapides flottantes (accessibles d'une main) :
    - **Rechercher un itinéraire** (ouvre le tiroir de planification).
    - **Enregistrer / Pause / Reprendre / Stop**.
    - **Signaler** (menu radial/feuille en 1–2 taps : *Danger*, *Travaux*, *Ralentissement*).
    - **Recentrer** (affiché dès que l'utilisateur quitte le suivi automatique).

### 3.2 Mode Itinéraire (A → [étapes] → B)

- Tiroir ou feuille inférieure permettant de :
  - Rechercher une **destination** via `PlaceAutocomplete.vue` (Photon).
  - Ajouter / réordonner / supprimer des **étapes intermédiaires**.
  - Choisir le **mode de transport** (`car`, `motorcycle`, `bike` — pré-sélectionné depuis les préférences utilisateur).
  - Activer/désactiver **éviter les autoroutes** (`avoid_highways`) et **éviter les péages** (`avoid_tolls`).
  - Visualiser la distance/durée estimée calculée par Valhalla avant de lancer.
  - Bascule **« Enregistrer ce trajet »** activée par défaut (désactivable en 1 tap avant le départ).
- Pendant le guidage :
  - Réutilisation du pipeline de guidage existant ([useNavigation.ts](file:///home/kylian/Projects/TripMaker/frontend/src/composables/useNavigation.ts), `NavHud.vue`, `LaneGuidanceBar.vue`, `valhalla_service.py`).
  - Recalcul automatique (`reroute`) en cas de sortie d'itinéraire, en conservant les options (`avoid_highways`, `avoid_tolls`) et les étapes restantes.
  - La trace parcourue réelle continue d'être enregistrée indépendamment de la trace théorique.

### 3.3 Fin d'enregistrement : Sauvegarder ou jeter

Lorsque l'utilisateur appuie sur **Stop** (ou arrive à destination) :

- Une modale récapitulative affiche : distance réelle, durée, vitesse moyenne, tracé miniature et option de titre (pré-rempli ex: *« Balade du 31 déc. »* ou *« Départ → Arrivée »*).
- Deux actions principales :
  - **Jeter le trajet** : supprime immédiatement le buffer local (avec confirmation si le trajet dépasse ex. 500 m ou 2 min).
  - **Enregistrer dans mes voyages** : crée un `Trip` (statut `completed`, `completed_at = now`) contenant :
    - `start_*`, `end_*` dérivés des premier/dernier points GPS valides.
    - `route_geojson` = trace GPS réellement enregistrée (simplifiée/nettoyée des points aberrants).
    - `total_distance_meters` et `total_duration_seconds` réels.
    - `transport_mode`, `avoid_highways`, `avoid_tolls`.
    - Étapes éventuelles si le trajet provient d'un itinéraire guidé.
- Si l'utilisateur est **hors-ligne** au moment d'enregistrer, la session reste en file d'attente locale (`pending_sync`) et est envoyée dès le retour du réseau (notification discrète dans l'app).

---

## 4. Signalements communautaires temps réel

### 4.1 Types et expiration automatique

| Type (`category`) | Libellé FR | Expiration par défaut | Note |
| :--- | :--- | :--- | :--- |
| `slowdown` | Ralentissement | 30 minutes | Optionnelle |
| `danger` | Danger | 2 heures | Optionnelle |
| `roadworks` | Travaux | 24 heures | Optionnelle |
| `radar` | Radar | Aucune (permanent, retrait manuel uniquement) | Désactivée (grisée / ignorée) |

### 4.2 Visibilité et interactions

- **Portée** : tous les utilisateurs authentifiés de l'instance TripMaker (pas restreint aux amis).
- **Création** : depuis le bouton **Signaler** de la carte live, capture automatiquement la position GPS courante (avec possibilité d'ajuster légèrement ou d'ajouter une note courte optionnelle).
- **Affichage** : marqueurs/icônes distincts sur la carte live, filtrés par la *bounding box* courante et non expirés (`expires_at IS NULL OR expires_at > UTC_TIMESTAMP()`).
- **Interface** : la Carte live réutilise la même interface de guidage et les mêmes contrôles latéraux de carte que le guidage d'un voyage prédéfini (`NavHud.vue` / `NavigationView.vue`), avec bascule automatique jour/nuit/tunnel via `sunAndTunnel.ts`.
- **Synchronisation** :
  - Polling léger (ex. toutes les 20–30 s sur la bbox visible) ou SSE dédié (`/api/v1/live/reports/stream`).
  - Les signalements créés hors-ligne peuvent être mis en file d'attente locale avec horodatage, ou désactivés avec un message clair si le réseau est absent.
- **Note d'architecture** : cette fonctionnalité fait évoluer le hors-périmètre de [00-Architecture.md](file:///home/kylian/Projects/TripMaker/specs/00-Architecture.md#L108) pour les signalements communautaires de l'instance, incluant les radars saisis manuellement (toujours sans API trafic payante).

---

## 5. Architecture technique proposée

### 5.1 Frontend (`frontend/src/`)

- **Menu & routing** :
  - [AppLayout.vue](file:///home/kylian/Projects/TripMaker/frontend/src/layouts/AppLayout.vue) : ajouter l'onglet `live` (**« Carte live »**, icône `Navigation` ou `Radio` de `lucide-vue-next`) dans `tabs`.
  - [router/index.ts](file:///home/kylian/Projects/TripMaker/frontend/src/router/index.ts) : ajouter `/live` (`name: 'live-map'`, `meta: { layout: 'nav', title: 'Carte live' }`).
- **Nouvelle vue & composants** :
  - `views/LiveMapView.vue` : orchestration minimap libre, mode itinéraire, enregistrement et signalements.
  - `components/live/LiveRouteSheet.vue` : recherche Photon, étapes intermédiaires, toggles `avoid_highways` / `avoid_tolls`, prévisualisation.
  - `components/live/LiveHud.vue` : compteur d'enregistrement, vitesse/limite, boussole compacte, bascule 2D/3D, boutons Record/Pause/Stop/Signaler.
  - `components/live/LiveReportModal.vue` : création rapide d'un signalement.
  - `components/live/LiveSaveModal.vue` : choix *Sauvegarder comme Trip* vs *Jeter* + édition du titre.
- **Évolution de [TripMap.vue](file:///home/kylian/Projects/TripMaker/frontend/src/components/map/TripMap.vue)** :
  - Ajouter les props `variant?: 'default' | 'game'` (style minimap contrasté), `liveTrackCoords?: [number, number][]` (couche trace brillante), `reports?: LiveReport[]`, `pitch3d?: boolean`.
  - Exposer un toggle 2D/3D conservant le suivi utilisateur et la boussole.
- **Stores & composables** :
  - `stores/liveRecording.ts` : état de la session d'enregistrement (`idle | recording | paused | review`), points GPS, distance/durée cumulées, options d'itinéraire, `pendingSync`.
  - `composables/useLiveRecording.ts` : échantillonnage GPS intelligent (filtre de précision + distance minimale pour limiter le bruit à l'arrêt), calcul cumulé distance/durée, persistance locale immédiate (SQLite Tauri / IndexedDB Web) pour résister aux fermetures/pertes réseau.
  - `composables/useLiveReports.ts` : fetch par bbox, polling/SSE, création et file hors-ligne.

### 5.2 Backend (`backend/app/`)

- **Calcul d'itinéraire ad-hoc (sans créer de Trip)** :
  - `POST /api/v1/live/route` : reçoit `origin`, `destination`, `waypoints[]`, `transport_mode`, `avoid_highways`, `avoid_tolls` → appelle `valhalla_service.compute_route` (+ `enrich_valhalla_traffic_controls`) et renvoie `route_geojson`, `valhalla_response`, distance et durée.
- **Sauvegarde d'un trajet enregistré** :
  - `POST /api/v1/trips/from-recording` (ou extension de `Trip`) : crée un `Trip` `completed` à partir de la trace GPS enregistrée, du titre, du `transport_mode`, des options d'évitement et des étapes éventuelles.
  - Champs optionnels recommandés sur `Trip` : `source` (`'generated' | 'live_recorded'`, défaut `'generated'`) et `recorded_at` si besoin de distinguer l'origine dans l'UI.
- **Signalements temps réel (`live_reports`)** :
  - Nouvelle table `live_reports` :
    - `id` (BIGINT PK)
    - `user_id` (FK `users.id`, `ON DELETE CASCADE`)
    - `category` (ENUM `'slowdown'`, `'danger'`, `'roadworks'`, `'radar'`)
    - `latitude` (DECIMAL 10,7), `longitude` (DECIMAL 10,7)
    - `note` (VARCHAR 160, nullable — ignorée et désactivée pour `'radar'`)
    - `created_at` (DateTime UTC)
    - `expires_at` (DateTime UTC, nullable — `NULL` pour `'radar'`, indexé)
  - Endpoints :
    - `GET /api/v1/live/reports?min_lat=&min_lng=&max_lat=&max_lng=` : renvoie les signalements actifs (`expires_at > now`) dans la bbox.
    - `POST /api/v1/live/reports` : crée un signalement avec `expires_at` calculé côté serveur selon `category`.
    - `DELETE /api/v1/live/reports/{id}` : permet au créateur de retirer son signalement.

---

## 6. Critères d'acceptation (v1)

1. Un bouton **« Carte live »** apparaît dans le rail desktop et le tiroir mobile de `AppLayout.vue`.
2. L'ouverture de `/live` affiche immédiatement la minimap style jeu vidéo centrée sur l'utilisateur, sans étape intermédiaire.
3. L'utilisateur peut basculer en 2D / 3D, recentrer la carte et voir la boussole compacte.
4. L'utilisateur peut démarrer, mettre en pause, reprendre et arrêter l'enregistrement d'une balade libre ; la trace parcourue s'affiche de façon brillante derrière le véhicule.
5. L'utilisateur peut rechercher une destination, ajouter des étapes intermédiaires, activer *éviter autoroutes / péages*, lancer le guidage (avec enregistrement activé par défaut mais désactivable en 1 tap).
6. À l'arrêt, l'utilisateur peut soit **sauvegarder** le trajet comme un nouveau `Trip` (visible dans *Voyages* / *Souvenirs* et exportable en GPX), soit **le jeter**.
7. En cas de perte réseau, la trace GPS continue d'être enregistrée localement sans perte et peut être synchronisée dès le retour de la connexion.
8. Les signalements (`slowdown`, `danger`, `roadworks`, `radar`) sont visibles par tous les utilisateurs de l'instance ; les trois premiers expirent automatiquement et les radars restent jusqu'à retrait manuel avec champ de note grisé/indisponible.

---

## 7. Points hors périmètre (v1)

- Trafic temps réel issu d'APIs propriétaires payantes.
- Téléchargement automatique de tuiles PMTiles autour de la position courante pendant la balade libre.
- Système de vote/confirmation (« Toujours là » / « Disparu ») sur les signalements (envisageable en v2).
