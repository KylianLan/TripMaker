# Architecture & Spécifications — TripMaker

## Sommaire

1. [Description de l'application](#1-description-de-lapplication)
2. [Fonctionnalités](#2-fonctionnalités)
   - [Must Have (MVP — P0)](#must-have-mvp--p0)
   - [Nice to Have (Phase 2 — P1)](#nice-to-have-phase-2--p1)
   - [Wishlist (Phase 3 — P2)](#wishlist-phase-3--p2)
   - [Hors périmètre](#hors-périmètre)
3. [Stack technique](#3-stack-technique)
   - [Schéma d'architecture globale](#schéma-darchitecture-globale)
   - [Détail des technologies](#détail-des-technologies)
   - [Pipeline de génération hybride (anti-hallucination)](#pipeline-de-génération-hybride-anti-hallucination)
   - [Cycle de vie des voyages (#4 et #16)](#cycle-de-vie-des-voyages-4-et-16)
4. [Structure du projet](#4-structure-du-projet)
5. [Schéma de la base de données (SQL)](#5-schéma-de-la-base-de-données-sql)
6. [Contrats d'API](#6-contrats-dapi)
7. [Déploiement sur serveur Debian (sans Docker)](#7-déploiement-sur-serveur-debian-sans-docker)

---

## 1. Description de l'application

**TripMaker** est une application multi-plateformes de génération, de partage et de guidage de **mini roadtrips** (voyages courts) adaptés au mode de transport (**voiture**, **moto** ou **vélo**). Elle a pour objectifs principaux de :

* **Générer automatiquement des itinéraires courts et réalistes** à partir d'un point de départ / d'arrivée, d'une distance maximale, d'un temps maximum, du véhicule choisi et d'éventuelles zones à éviter, grâce à un moteur hybride **IA locale + Cartographie Open-Source**.
* **Garantir une prise en main progressive** : dès le MVP (`P0`), l'utilisateur peut exporter son tracé en **GPX** ou l'ouvrir dans son GPS externe favori ; la carte interactive et les fonctions sociales entre amis arrivent en Phase 2 (`P1`), puis le guidage embarqué, le hors-ligne, le Google Login et le récapitulatif mensuel des voyages en Phase 3 (`P2`).
* **Respecter les contraintes matérielles et d'hébergement** : 100 % open-source, sans aucune API propriétaire payante pour la génération/cartographie, hébergée nativement sur un serveur **Debian sans Docker** équipé d'une **NVIDIA GTX 1060**.

L'application repose sur un **code source front-end unique** (**Vue.js 3 + Tauri 2.0**) ciblant le **Web** (navigateur), le **Desktop** (Linux, Windows, macOS) et le **Mobile** (Android, iOS), connecté à une API REST **Python FastAPI** adossée à **MariaDB** et propulsée par **Ollama** en local.

---

## 2. Fonctionnalités

Les fonctionnalités ci-dessous reflètent exactement les 16 issues du dépôt `KylianLan/TripMaker` et leurs priorités dans le backlog officiel (`P0`, `P1`, `P2`).

### Must Have (MVP — P0)

* **Créer un compte (`#11`)** :
  * Inscription par nom, adresse e-mail et mot de passe.
  * Envoi d'un courriel de validation contenant un lien/jeton à usage unique pour activer le compte (`email_verified_at`).
* **Se connecter à un compte existant (`#12`)** :
  * Connexion par adresse e-mail et mot de passe, délivrant un Bearer Token lié à l'appareil (`personal_access_tokens`).
* **Choisir un mode de transport (`#9`)** :
  * **Voiture** (`car`) : capacité maximale de `_x_` personnes (`_x_` configuré par l'utilisateur selon la capacité de sa voiture, par défaut 5).
  * **Moto** (`motorcycle`) : capacité maximale de **2** personnes.
  * **Vélo** (`bike`) : **aucune limite** de voyageurs (`max_passengers = NULL`).
* **Générer un voyage (`#1`)** :
  * Paramètres d'entrée : point de départ `<==>` point d'arrivée (boucle si identiques, aller simple sinon), distance maximale, temps maximum et zones à éviter.
  * Suivi en temps réel de l'avancement via **Server-Sent Events (SSE)**.
* **Visualiser l'itinéraire sur un GPS externe (`#6`)** :
  * Export du roadtrip complet au format standard **GPX** (`<wpt>` pour les étapes + `<trk>` pour la trace routière Valhalla).
  * Génération automatique de liens profonds (*Deep Links*) prêts à l'emploi pour ouvrir l'itinéraire dans une autre application GPS (**Google Maps**, **Waze**, **OsmAnd**, **Apple Plans** / URI `geo:`).
* **Supprimer un voyage passé (`#4`)** :
  * **Suppression automatique de l'espace actif** à la fin du voyage (passage au statut `completed` avec horodatage `completed_at`, conservé en base de données pour alimenter la vue récapitulative `#16`).
  * **Suppression manuelle** si le créateur décide de ne pas effectuer ce voyage (statut `cancelled` + *Soft Delete* `deleted_at`).
  * **Retrait par un invité** : un utilisateur invité à un voyage peut le retirer de sa propre liste (`trip_members.status = 'left'`) sans le supprimer pour le créateur ni les autres participants.

### Nice to Have (Phase 2 — P1)

* **Visualiser l'itinéraire sur l'application (`#7`)** :
  * Carte interactive **MapLibre GL JS** intégrée directement dans l'application (fonds vectoriels **OpenFreeMap**).
  * Déplacement, zoom fluide et affichage de tous les points de passage importants avec leurs détails (résumé Wikipedia, photo Wikimedia, récit IA).
* **Modifier un voyage (`#8`)** :
  * Modifier l'itinéraire (réordonner les points de passage).
  * Changer le mode de transport (`car`, `motorcycle`, `bike`) avec recalcul automatique de l'itinéraire et vérification de la capacité.
  * Faire réévaluer un point de passage par Ollama pour obtenir une alternative.
  * Supprimer un point de passage avec recalcul automatique.
* **Ajouter des amis (`#15`)** :
  * Envoyer une demande d'ami à un autre utilisateur.
  * Accepter ou refuser une demande d'ami reçue.
* **Partager un voyage (`#2`)** :
  * Partager un voyage avec ses amis (`role = 'viewer'`) afin que les autres conducteurs potentiels ou passagers puissent consulter la route.
  * Retirer l'accès au voyage à un ami à tout moment (`status = 'revoked'`).
* **Inviter un ami à voyager (`#5`)** :
  * Inviter un ami à effectuer le voyage accompagné (`role = 'traveler'`), sous réserve du respect de la capacité maximale du mode de transport (`#9`).
  * Accepter ou refuser une invitation à voyager reçue.

### Wishlist (Phase 3 — P2)

* **Être guidé pendant la route (`#3`)** :
  * Guidage visuel avec instructions *turn-by-turn* affichées en temps réel sur la carte embarquée.
  * Guidage oral par synthèse vocale indiquant les directions pendant la conduite (propulsé par la crate Rust **`ferrostar`** dans Tauri 2.0 + `tauri-plugin-geolocation`).
* **Éviter une zone donnée (`#10`)** :
  * Sélectionner interactivement une zone polygonale directement sur la carte.
  * Associer un **motif** (`danger`, `roadworks`, `weather`, `traffic`, `other` + précision textuelle) afin d'informer les amis partageant le voyage.
  * Modifier ou supprimer une zone à éviter avec recalcul de l'itinéraire.
* **Accéder à mes voyages hors-ligne (`#13`)** :
  * Télécharger un voyage complet (étapes, trace GeoJSON, réponse Valhalla pour Ferrostar, images et tuiles vectorielles PMTiles de la *bounding box*).
  * Accéder aux voyages téléchargés sans connexion Internet via SQLite embarqué (`tauri-plugin-sql`) et stockage local (`tauri-plugin-fs`).
* **Se connecter via son compte Google (`#14`)** :
  * Créer un compte ou se connecter à un compte existant via **Google OAuth 2.0**.
* **Consulter mes voyages passés (`#16`)** :
  * Consulter un récapitulatif de ses voyages passés, qui n'apparaissent qu'**1 mois après avoir été effectués** (`completed_at <= UTC_TIMESTAMP() - INTERVAL 1 MONTH`).

### Hors périmètre

#### Hors périmètre MVP (`P0`)
* **Carte interactive embarquée dans l'app (`#7`) et édition avancée (`#8`)** : réservées à la Phase 2 (`P1`). En MVP, la visualisation repose sur la liste détaillée des étapes, l'export GPX et l'ouverture dans un GPS externe (`#6`).
* **Réseau d'amis, partage et invitations (`#15`, `#2`, `#5`)** : réservés à la Phase 2 (`P1`), bien que les tables `friendships` et `trip_members` soient anticipées dans le schéma SQL.
* **Guidage vocal/visuel embarqué (`#3`), mode hors-ligne (`#13`), sélection graphique des zones évitées avec motif (`#10`), Google Login (`#14`) et récapitulatif à +1 mois (`#16`)** : réservés à la Phase 3 (`P2`).

#### Hors périmètre global
* **APIs payantes ou propriétaires** : aucune dépendance à Google Maps API (hors Deep Links URI gratuits pour ouvrir l'app GPS du téléphone), Mapbox, OpenAI ou Anthropic.
* **Conteneurisation Docker** : tout le backend et les services locaux tournent nativement sur Debian.
* **Trafic temps réel, alertes radar et réservations commerciales** (hôtels, restaurants).
* **Messagerie / chat en temps réel** entre amis.

---

## 3. Stack technique

### Schéma d'architecture globale

```mermaid
flowchart TB
    subgraph Clients["Clients Multi-plateformes (Code source unique)"]
        Web["Application Web (Navigateur)"]
        Desktop["Application Desktop (Linux / Windows / macOS)"]
        Mobile["Application Mobile (Android / iOS)"]
    end

    subgraph Frontend["Front-end Vue 3 & Couche Native Tauri 2.0"]
        Vue["Vue.js 3 (Composition API + Pinia + Zod)"]
        MapGPX["MVP Export GPX & Deep Links GPS / Phase 2 MapLibre GL JS"]
        NativeP3["Phase 3 Tauri 2.0 (Ferrostar Turn-by-Turn + SQLite Offline + GPS)"]

        Vue <--> MapGPX
        Desktop & Mobile <--> NativeP3
        NativeP3 <--> Vue
    end

    subgraph Server["Serveur Debian Natif (Sans Docker)"]
        Nginx["Nginx (Statique Web + Reverse Proxy HTTPS + SSE)"]
        FastAPI["API REST Python FastAPI (Uvicorn + Pydantic v2 + Async)"]
        DB[("MariaDB (InnoDB utf8mb4 : Users, Trips, Friends, Cache POI)")]
        Ollama["Ollama Natif (systemd + NVIDIA GTX 1060)"]
        SMTP["Serveur SMTP / Relais Mail (Validation email #11)"]

        Nginx --> FastAPI
        FastAPI <--> DB
        FastAPI <-->|"JSON Schema / Semaphore GPU"| Ollama
        FastAPI -.->|"aiosmtplib"| SMTP
    end

    subgraph OpenServices["Services Open-Source (Carto & POI)"]
        Valhalla["Valhalla Routing (auto / motorcycle / bicycle + exclude_polygons)"]
        POI["Overpass API + Photon + Wikipedia / Wikimedia"]
        Tiles["Phase 2-3 Tuiles Vectorielles (OpenFreeMap / PMTiles Offline)"]
    end

    Web & Desktop & Mobile --> Vue
    Vue <-->|"Axios JSON & SSE (HTTPS)"| Nginx
    MapGPX -.->|"Tuiles carto (P1/P2)"| Tiles
    FastAPI -.->|"Itinéraires & Manœuvres"| Valhalla
    FastAPI -.->|"POI, Géocodage & Photos"| POI
```

### Détail des technologies

| Couche | Technologies | Phase | Rôle |
| :--- | :--- | :--- | :--- |
| **Clients** | Web (Navigateur), Desktop (Linux/Windows/macOS), Mobile (Android/iOS) | **MVP (P0)** | Clients multi-plateformes issus d'un code source front-end unique |
| **Front-end UI** | Vue.js 3 (Composition API), TypeScript, Vue Router, CSS Custom, Lucide Icons | **MVP (P0)** | Interface utilisateur réactive, formulaires de génération, liste des étapes |
| **État & Validation** | Pinia, VueUse, Axios, Vee-Validate, Zod, Day.js | **MVP (P0)** | Gestion d'état, communication HTTP/SSE, validation alignée sur Pydantic v2 |
| **Export GPS Externe** | `gpxpy` (Backend) + Deep Links URI (`google.maps`, `waze://`, `osmand`, `geo:`) | **MVP (P0)** | Export de fichiers `.gpx` conformes et ouverture directe sur GPS tiers (`#6`) |
| **Back-end** | **Python 3.11+** avec **FastAPI**, Uvicorn, `httpx.AsyncClient`, `shapely` | **MVP (P0)** | API REST `/api/v1`, validation Pydantic v2, SSE temps réel, filtrage géométrique |
| **ORM & Migrations** | **SQLAlchemy 2.0 (async)** + `asyncmy` + **Alembic** | **MVP (P0)** | Accès asynchrone MariaDB et migrations SQL versionnées |
| **Auth & Courriels** | Bearer Token SHA-256 (`personal_access_tokens`), **Argon2id** (`pwdlib`), **`aiosmtplib`** | **MVP (P0)** | Inscription, envoi d'e-mail de confirmation (`#11`) et sessions multi-appareils (`#12`) |
| **Base de données** | **MariaDB** (natif Debian, `InnoDB`, `utf8mb4_unicode_ci`) | **MVP (P0)** | Stockage utilisateurs, voyages, membres, amis, zones évitées et cache POI |
| **Moteur IA local** | **Ollama** natif Debian (`systemd`) sur **NVIDIA GTX 1060** | **MVP (P0)** | Sélection et scénarisation JSON stricte des étapes sans accès cloud payant |
| **Routing & POI** | **Valhalla** (`auto`, `motorcycle`, `bicycle`), **Overpass API**, **Photon**, **Wikipedia API** | **MVP (P0)** | Calcul d'itinéraires multi-véhicules avec `exclude_polygons` et POI réels |
| **Cartographie App** | **MapLibre GL JS** (`maplibre-gl`) + **OpenFreeMap** | **Phase 2 (P1)** | Carte vectorielle interactive intégrée et édition visuelle des étapes (`#7`, `#8`) |
| **Navigation Embarquée** | Tauri 2.0 (Rust) + crate **`ferrostar`** + `tauri-plugin-geolocation` + TTS | **Phase 3 (P2)** | Guidage *turn-by-turn* visuel et vocal exploitant `valhalla_response` (`#3`) |
| **Hors-Ligne & OAuth** | `tauri-plugin-sql` (SQLite), `tauri-plugin-fs`, PMTiles, Google OAuth 2.0 | **Phase 3 (P2)** | Téléchargement complet des voyages (`#13`) et connexion Google (`#14`) |
| **Serveur Debian** | **Debian Linux**, **Nginx**, **`systemd`**, Certbot (Let's Encrypt) | **MVP (P0)** | Hébergement natif **sans Docker**, reverse proxy SSE et gestion des daemons |

---

### Pipeline de génération hybride (anti-hallucination)

Pour garantir que chaque lieu proposé existe réellement et respecte les contraintes de distance, de temps, de véhicule et de zones à éviter (`#1`, `#9`), le backend exécute un pipeline en **5 étapes** streamé au client via **SSE** :

```mermaid
flowchart LR
    A["1. File GPU & Contraintes"] --> B["2. Collecte POI (Overpass + Cache + Shapely)"]
    B --> C["3. Scénarisation JSON (Ollama GTX 1060)"]
    C --> D["4. Enrichissement (Photon + Wikipedia)"]
    D --> E["5. Routage Valhalla + Export GPX / DB"]
```

1. **Verrou GPU & Calcul de zone** : Le job entre dans la file asynchrone protégée par `asyncio.Semaphore(1)` afin de ne jamais saturer la VRAM de la GTX 1060. FastAPI détermine la *bounding box* de recherche selon le point de départ, l'arrivée (ou boucle) et la distance/durée maximale.
2. **Collecte des POI réels & Filtrage des zones évitées** : FastAPI interroge la table `pois` en MariaDB (cache TTL 7 jours) puis complète via **Overpass API**. Les POI tombant à l'intérieur des polygones `avoid_zones` sont immédiatement écartés côté Python via **`shapely`** avant même d'être soumis à l'IA.
3. **Sélection & Scénarisation IA (Ollama JSON Schema)** : Ollama reçoit le mode de transport (`car`, `motorcycle`, `bike`), le temps/distance max et la liste de POI réels filtrés. Contraint par un **JSON Schema strict (Pydantic)**, le LLM sélectionne uniquement parmi les `poi_id` fournis, les ordonne et rédige un court récit pour chaque arrêt.
4. **Validation & Enrichissement** : Chaque POI retenu est enrichi en parallèle via `httpx.AsyncClient` (résumé Wikipedia FR, image libre Wikimedia Commons, géocodage Photon pour les points départ/arrivée).
5. **Routage Valhalla & Vérification des bornes** : FastAPI appelle **Valhalla** avec le profil adapté (`auto`, `motorcycle` ou `bicycle`) et le paramètre `exclude_polygons` pour les zones à éviter. Si la distance ou durée dépasse les limites (`max_distance_meters` / `max_duration_seconds`), une passe de réduction retire l'étape la plus excentrée et recalcule avant de sauvegarder le voyage en MariaDB et d'émettre l'événement SSE `completed`.

---

### Cycle de vie des voyages (`#4` et `#16`)

Les issues `#4` (*Supprimer un voyage passé*) et `#16` (*Consulter mes voyages passés 1 mois après l'avoir effectué*) imposent un cycle de vie précis géré par le champ `trips.status` et les horodatages `scheduled_end_at`, `completed_at`, `deleted_at` :

* **`planned` / `in_progress`** : Le voyage est visible dans l'espace actif (`GET /api/v1/trips`).
* **Fin du voyage (`#4` automatique ou action `POST /trips/{id}/complete`)** :
  * Le voyage passe en `status = 'completed'` avec `completed_at = NOW()`.
  * Il disparaît immédiatement de l'espace actif (`GET /api/v1/trips` exclut `completed` et `cancelled`) afin de ne pas polluer la liste de l'utilisateur.
  * Une tâche planifiée légère côté serveur (ou contrôle à la volée lors de la requête `GET /trips` basé sur `scheduled_end_at < NOW()`) automatise ce passage en `completed` à la fin prévue du voyage.
* **Suppression manuelle (`DELETE /trips/{id}`) (`#4`)** :
  * Si l'utilisateur est le **créateur** : le voyage passe en `status = 'cancelled'` et `deleted_at = NOW()` (il ne réapparaîtra jamais, même dans le récapitulatif).
  * Si l'utilisateur est un **invité / participant** (`trip_members`) : sa ligne passe à `status = 'left'` (le voyage est retiré uniquement de sa liste personnelle).
* **Récapitulatif 1 mois après (`#16`, Phase 3)** :
  * `GET /api/v1/trips/past-recap` retourne exclusivement les voyages `status = 'completed'`, `deleted_at IS NULL`, et dont `completed_at <= UTC_TIMESTAMP() - INTERVAL 30 DAY`.

---

## 4. Structure du projet

Le dépôt est organisé autour de **4 dossiers racines** (`backend`, `frontend`, `deploy`, `specs`) :

```text
TripMaker/
├── backend/                              # API REST Python FastAPI + SQLAlchemy + Ollama
│   ├── alembic/                          # Migrations MariaDB
│   │   ├── versions/
│   │   └── env.py
│   ├── app/
│   │   ├── api/
│   │   │   ├── deps.py                   # Dépendances FastAPI (DB async, current_user verified)
│   │   │   └── v1/
│   │   │       ├── router.py             # Agrégateur des routes /api/v1
│   │   │       └── endpoints/
│   │   │           ├── auth.py           # MVP: register, verify-email, login, logout, me (P2: google)
│   │   │           ├── geo.py            # MVP: autocomplete, reverse (Photon)
│   │   │           ├── trips.py          # MVP: CRUD, generate, SSE, complete, gpx (P2: reroute, recap)
│   │   │           ├── stops.py          # P1: reorder, delete, regenerate d'étapes
│   │   │           ├── friends.py        # P1: demandes et liste d'amis (#15)
│   │   │           ├── invitations.py    # P1: partage viewer (#2) & invitations traveler (#5)
│   │   │           └── avoid_zones.py    # P2: CRUD zones à éviter avec motif (#10)
│   │   ├── core/
│   │   │   ├── config.py                 # Pydantic BaseSettings (.env : DB, SMTP, OLLAMA_MODEL, VALHALLA_URL)
│   │   │   ├── database.py               # Engine SQLAlchemy async (asyncmy) & SessionLocal
│   │   │   ├── gpu_queue.py              # asyncio.Semaphore(1) protégeant la VRAM GTX 1060
│   │   │   └── security.py               # Argon2id (pwdlib) + SHA-256 tokens + validation email
│   │   ├── models/                       # Modèles ORM SQLAlchemy 2.0 (10 tables)
│   │   │   ├── user.py
│   │   │   ├── email_verification.py
│   │   │   ├── token.py
│   │   │   ├── friendship.py
│   │   │   ├── poi.py
│   │   │   ├── trip.py
│   │   │   ├── trip_stop.py
│   │   │   ├── trip_member.py
│   │   │   ├── trip_avoid_zone.py
│   │   │   └── generation_job.py
│   │   ├── schemas/                      # Schémas Pydantic v2 (alignés 1:1 sur Zod côté front)
│   │   │   ├── auth.py
│   │   │   ├── geo.py
│   │   │   ├── trip.py
│   │   │   ├── social.py
│   │   │   ├── avoid_zone.py
│   │   │   └── llm_output.py             # JSON Schema strict transmis à Ollama
│   │   ├── services/                     # Logique métier & clients externes async
│   │   │   ├── mail_service.py           # MVP: envoi email validation via aiosmtplib (#11)
│   │   │   ├── gpx_service.py            # MVP: génération XML GPX via gpxpy (#6)
│   │   │   ├── external_gps_service.py   # MVP: construction Deep Links Google Maps / Waze / OsmAnd (#6)
│   │   │   ├── ollama_service.py         # MVP: appels locaux Ollama + JSON Schema
│   │   │   ├── overpass_service.py       # MVP: requêtes Overpass + cache table pois + filtre shapely
│   │   │   ├── photon_service.py         # MVP: autocomplétion & géocodage
│   │   │   ├── wikipedia_service.py      # MVP: résumés Wikipedia FR + images Wikimedia
│   │   │   ├── valhalla_service.py       # MVP: routing auto / motorcycle / bicycle + exclude_polygons
│   │   │   └── trip_generator.py         # MVP: orchestrateur du pipeline 5 étapes + SSE
│   │   └── main.py                       # Point d'entrée FastAPI + CORS + lifespan
│   ├── tests/
│   │   ├── conftest.py
│   │   ├── unit/
│   │   └── integration/
│   ├── alembic.ini
│   └── pyproject.toml                    # fastapi, sqlalchemy, asyncmy, httpx, gpxpy, shapely, aiosmtplib...
│
├── frontend/                             # Client Multi-plateformes Vue.js 3 + Tauri 2.0
│   ├── public/
│   ├── src/
│   │   ├── api/                          # Client Axios typé par domaine
│   │   ├── assets/
│   │   │   ├── images/
│   │   │   └── styles/
│   │   ├── components/
│   │   │   ├── common/                   # Boutons, modales, sélecteur véhicule/capacité
│   │   │   ├── trip/                     # MVP: formulaire génération, flux SSE, liste étapes
│   │   │   ├── export/                   # MVP: téléchargement GPX & boutons GPS externes (#6)
│   │   │   ├── map/                      # P1: carte MapLibre GL JS & dessin polygone P2
│   │   │   ├── friends/                  # P1: gestion amis, partage & invitations (#15, #2, #5)
│   │   │   ├── navigation/               # P2: HUD guidage visuel & vocal Ferrostar (#3)
│   │   │   └── offline/                  # P2: téléchargement & stockage local (#13)
│   │   ├── composables/
│   │   │   ├── useTripStream.ts          # MVP: écoute SSE de génération
│   │   │   ├── useExternalGps.ts         # MVP: ouverture GPX / URI GPS externe
│   │   │   ├── useMapLibre.ts            # P1/P2: carte MapLibre online & PMTiles offline
│   │   │   ├── useNavigation.ts          # P2: bridge Tauri <-> Ferrostar + GPS + TTS
│   │   │   └── useOfflineSync.ts         # P2: synchro différentielle (?updated_after=) + SQLite
│   │   ├── layouts/                      # AuthLayout, AppLayout, NavigationLayout (P2)
│   │   ├── router/                       # Routes Vue Router + guards auth + vérification email
│   │   ├── schemas/                      # Schémas Zod (alignés sur Pydantic v2)
│   │   ├── stores/                       # Pinia (auth, trips, friends, offline, navigation)
│   │   ├── types/                        # Interfaces TypeScript générées depuis OpenAPI
│   │   ├── utils/                        # Day.js, formatage distances, gestion erreurs
│   │   └── views/                        # Login, Register, VerifyEmail, Generator, Trips, TripDetail, Friends, PastRecap
│   └── src-tauri/                        # Couche native Tauri 2.0 (Desktop + Mobile)
│       ├── capabilities/
│       ├── icons/
│       ├── Cargo.toml                    # P0 minimal (shell/opener pour GPX/GPS) -> P2 (+ ferrostar, sql, fs, geolocation)
│       └── src/
│           ├── navigation/               # P2: intégration crate ferrostar (parser Valhalla)
│           ├── commands.rs
│           └── lib.rs
│
├── deploy/                               # Configuration serveur Debian NATIF (SANS DOCKER)
│   ├── nginx/
│   │   └── tripmaker.conf                # Statique dist + API + proxy_buffering off SSE
│   ├── systemd/
│   │   ├── tripmaker-api.service         # Uvicorn/Gunicorn FastAPI
│   │   └── ollama-override.conf          # Limite parallélisme VRAM GTX 1060
│   └── .env.example                      # DB, SMTP, OLLAMA_MODEL, VALHALLA_URL, GOOGLE_CLIENT_ID
│
└── specs/
    ├── 00-Architecture.md                # Ce document
    ├── api/
    └── database/
```

### Points clés de cohérence Front ↔ Back

* **`backend/app/schemas/` ↔ `frontend/src/schemas/`** : Les schémas **Pydantic v2** et **Zod** partagent exactement les mêmes noms de champs (`snake_case`) et règles de validation (notamment `max_passengers` selon le véhicule).
* **Contrat OpenAPI natif** : FastAPI expose `/openapi.json`, permettant d'aligner 1:1 les types TypeScript dans `frontend/src/types/`.
* **Anticipation du schéma SQL** : Comme pour `L-Inventaire`, les tables des Phases 2 et 3 (`friendships`, `trip_members`, `trip_avoid_zones`, `google_id`) sont présentes dans le script SQL dès le départ pour éviter toute refonte de clé étrangère lors des itérations suivantes.
* **Contrat Valhalla ↔ GPX / Ferrostar** : `trips.valhalla_response` est conservé côté serveur dès le MVP : il alimente `gpxpy` en MVP (`#6`), MapLibre en Phase 2 (`#7`), et `ferrostar` en Phase 3 (`#3`, `#13`).

---

## 5. Schéma de la base de données (SQL)

La base de données **MariaDB** suit les conventions `snake_case`, moteur `InnoDB`, encodage `utf8mb4_unicode_ci`, timestamps UTC et *Soft Deletes* (`deleted_at`).

```sql
-- =============================================================================
-- TripMaker - Script de création de base de données MariaDB
-- Architecture : Vue.js 3 + Tauri 2.0 + API Python FastAPI + Ollama (GTX 1060)
-- Hébergement  : Serveur Debian natif (sans Docker)
-- =============================================================================

SET NAMES utf8mb4;
SET time_zone = '+00:00';

CREATE DATABASE IF NOT EXISTS `tripmaker`
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

USE `tripmaker`;

SET FOREIGN_KEY_CHECKS = 0;

DROP TABLE IF EXISTS `trip_generation_jobs`;
DROP TABLE IF EXISTS `trip_avoid_zones`;
DROP TABLE IF EXISTS `trip_members`;
DROP TABLE IF EXISTS `trip_stops`;
DROP TABLE IF EXISTS `trips`;
DROP TABLE IF EXISTS `pois`;
DROP TABLE IF EXISTS `friendships`;
DROP TABLE IF EXISTS `personal_access_tokens`;
DROP TABLE IF EXISTS `email_verification_tokens`;
DROP TABLE IF EXISTS `users`;

SET FOREIGN_KEY_CHECKS = 1;

-- =============================================================================
-- 1. UTILISATEURS, VALIDATION EMAIL & TOKENS MULTI-APPAREILS (#11, #12, #14)
-- =============================================================================

CREATE TABLE `users` (
  `id`                   BIGINT UNSIGNED  NOT NULL AUTO_INCREMENT,
  `name`                 VARCHAR(100)     NOT NULL,
  `email`                VARCHAR(255)     NOT NULL,
  `email_verified_at`    TIMESTAMP        NULL DEFAULT NULL COMMENT 'NULL tant que le courriel de validation (#11) n est pas confirme',
  `password_hash`        VARCHAR(255)     NULL DEFAULT NULL COMMENT 'Hash Argon2id ; NULL si compte cree uniquement via Google (#14)',
  `google_id`            VARCHAR(255)     NULL DEFAULT NULL COMMENT 'Phase 3 (#14) : identifiant Google OAuth sub',
  `default_car_capacity` TINYINT UNSIGNED NOT NULL DEFAULT 5 COMMENT 'Capacite par defaut (_x_) de la voiture de l utilisateur (#9)',
  `last_login_at`        TIMESTAMP        NULL DEFAULT NULL,
  `created_at`           TIMESTAMP        NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `updated_at`           TIMESTAMP        NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `users_email_unique` (`email`),
  UNIQUE KEY `users_google_id_unique` (`google_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE `email_verification_tokens` (
  `id`         BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `user_id`    BIGINT UNSIGNED NOT NULL,
  `token_hash` CHAR(64)        NOT NULL COMMENT 'Hash SHA-256 du jeton envoye par courriel (#11)',
  `expires_at` TIMESTAMP       NOT NULL,
  `used_at`    TIMESTAMP       NULL DEFAULT NULL,
  `created_at` TIMESTAMP       NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `email_verification_tokens_token_hash_unique` (`token_hash`),
  KEY `email_verification_tokens_user_id_foreign` (`user_id`),
  CONSTRAINT `email_verification_tokens_user_id_foreign`
    FOREIGN KEY (`user_id`) REFERENCES `users` (`id`)
    ON DELETE CASCADE ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE `personal_access_tokens` (
  `id`           BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `user_id`      BIGINT UNSIGNED NOT NULL,
  `device_name`  VARCHAR(255)    NOT NULL COMMENT 'Nom appareil (ex. Android Tauri, Firefox Linux)',
  `token_hash`   CHAR(64)        NOT NULL COMMENT 'Hash SHA-256 du Bearer token opaque',
  `last_used_at` TIMESTAMP       NULL DEFAULT NULL,
  `expires_at`   TIMESTAMP       NULL DEFAULT NULL,
  `created_at`   TIMESTAMP       NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `personal_access_tokens_token_hash_unique` (`token_hash`),
  KEY `personal_access_tokens_user_id_foreign` (`user_id`),
  CONSTRAINT `personal_access_tokens_user_id_foreign`
    FOREIGN KEY (`user_id`) REFERENCES `users` (`id`)
    ON DELETE CASCADE ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- =============================================================================
-- 2. LISTE D AMIS (#15 - Phase 2)
-- =============================================================================

CREATE TABLE `friendships` (
  `id`           BIGINT UNSIGNED                        NOT NULL AUTO_INCREMENT,
  `requester_id` BIGINT UNSIGNED                        NOT NULL,
  `addressee_id` BIGINT UNSIGNED                        NOT NULL,
  `status`       ENUM('pending', 'accepted', 'declined') NOT NULL DEFAULT 'pending',
  `responded_at` TIMESTAMP                              NULL DEFAULT NULL,
  `created_at`   TIMESTAMP                              NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `updated_at`   TIMESTAMP                              NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `friendships_pair_unique` (`requester_id`, `addressee_id`),
  KEY `friendships_addressee_status_index` (`addressee_id`, `status`),
  CONSTRAINT `friendships_requester_id_foreign`
    FOREIGN KEY (`requester_id`) REFERENCES `users` (`id`)
    ON DELETE CASCADE ON UPDATE CASCADE,
  CONSTRAINT `friendships_addressee_id_foreign`
    FOREIGN KEY (`addressee_id`) REFERENCES `users` (`id`)
    ON DELETE CASCADE ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- =============================================================================
-- 3. CACHE POI OPEN-SOURCE (Overpass OSM + Wikipedia / Wikimedia Commons)
-- =============================================================================

CREATE TABLE `pois` (
  `id`                BIGINT UNSIGNED                 NOT NULL AUTO_INCREMENT,
  `osm_type`          ENUM('node', 'way', 'relation') NOT NULL,
  `osm_id`            BIGINT UNSIGNED                 NOT NULL,
  `name`              VARCHAR(255)                    NOT NULL,
  `category`          VARCHAR(64)                     NOT NULL COMMENT 'viewpoint, castle, waterfall, village, monument, col...',
  `latitude`          DECIMAL(10, 7)                  NOT NULL,
  `longitude`         DECIMAL(10, 7)                  NOT NULL,
  `short_description` TEXT                            NULL DEFAULT NULL,
  `wikipedia_url`     VARCHAR(500)                    NULL DEFAULT NULL,
  `image_url`         VARCHAR(500)                    NULL DEFAULT NULL,
  `osm_tags`          JSON                            NULL DEFAULT NULL,
  `source`            ENUM('overpass', 'photon')      NOT NULL DEFAULT 'overpass',
  `cached_at`         TIMESTAMP                       NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `created_at`        TIMESTAMP                       NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `updated_at`        TIMESTAMP                       NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `pois_osm_type_osm_id_unique` (`osm_type`, `osm_id`),
  KEY `pois_lat_lng_index` (`latitude`, `longitude`),
  KEY `pois_category_index` (`category`),
  KEY `pois_cached_at_index` (`cached_at`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- =============================================================================
-- 4. VOYAGES / ROADTRIPS (#1, #4, #6, #7, #8, #9, #13, #16)
-- =============================================================================

CREATE TABLE `trips` (
  `id`                     BIGINT UNSIGNED                                    NOT NULL AUTO_INCREMENT,
  `creator_id`             BIGINT UNSIGNED                                    NOT NULL,
  `title`                  VARCHAR(180)                                       NOT NULL,
  `summary`                TEXT                                               NULL DEFAULT NULL,
  `transport_mode`         ENUM('car', 'motorcycle', 'bike')                  NOT NULL DEFAULT 'car' COMMENT 'Mode de transport (#9)',
  `max_passengers`         TINYINT UNSIGNED                                   NULL DEFAULT NULL COMMENT 'car = _x_ ; motorcycle = 2 ; bike = NULL (illimite) (#9)',
  `start_label`            VARCHAR(255)                                       NOT NULL,
  `start_lat`              DECIMAL(10, 7)                                     NOT NULL,
  `start_lng`              DECIMAL(10, 7)                                     NOT NULL,
  `end_label`              VARCHAR(255)                                       NOT NULL,
  `end_lat`                DECIMAL(10, 7)                                     NOT NULL,
  `end_lng`                DECIMAL(10, 7)                                     NOT NULL,
  `max_distance_meters`    INT UNSIGNED                                       NOT NULL COMMENT 'Distance maximale demandee (#1)',
  `max_duration_seconds`   INT UNSIGNED                                       NOT NULL COMMENT 'Temps maximum demande (#1)',
  `total_distance_meters`  INT UNSIGNED                                       NOT NULL DEFAULT 0,
  `total_duration_seconds` INT UNSIGNED                                       NOT NULL DEFAULT 0,
  `bbox_json`              JSON                                               NULL DEFAULT NULL COMMENT '[min_lng, min_lat, max_lng, max_lat]',
  `route_geojson`          LONGTEXT                                           NULL DEFAULT NULL COMMENT 'LineString GeoJSON pour carte (#7) et GPX (#6)',
  `valhalla_response`      LONGTEXT                                           NULL DEFAULT NULL COMMENT 'Reponse JSON brute Valhalla pour Ferrostar (#3) & offline (#13)',
  `status`                 ENUM('planned', 'in_progress', 'completed', 'cancelled') NOT NULL DEFAULT 'planned' COMMENT 'completed masque de l espace actif (#4) et sert au recap +1 mois (#16)',
  `scheduled_end_at`       TIMESTAMP                                          NULL DEFAULT NULL COMMENT 'Date/heure de fin prevue pour bascule auto en completed (#4)',
  `completed_at`           TIMESTAMP                                          NULL DEFAULT NULL COMMENT 'Horodatage reel de fin de voyage (#4 & #16)',
  `llm_model_used`         VARCHAR(100)                                       NULL DEFAULT NULL,
  `created_at`             TIMESTAMP                                          NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `updated_at`             TIMESTAMP                                          NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  `deleted_at`             TIMESTAMP                                          NULL DEFAULT NULL COMMENT 'Soft Delete manuel (#4) & synchro offline (#13)',
  PRIMARY KEY (`id`),
  KEY `trips_creator_status_sync_index` (`creator_id`, `status`, `updated_at`, `deleted_at`),
  KEY `trips_completed_recap_index` (`status`, `completed_at`),
  CONSTRAINT `trips_creator_id_foreign`
    FOREIGN KEY (`creator_id`) REFERENCES `users` (`id`)
    ON DELETE CASCADE ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- =============================================================================
-- 5. ÉTAPES / POINTS DE PASSAGE (#1, #7, #8)
-- =============================================================================

CREATE TABLE `trip_stops` (
  `id`                         BIGINT UNSIGNED   NOT NULL AUTO_INCREMENT,
  `trip_id`                    BIGINT UNSIGNED   NOT NULL,
  `poi_id`                     BIGINT UNSIGNED   NULL DEFAULT NULL,
  `position`                   SMALLINT UNSIGNED NOT NULL,
  `name`                       VARCHAR(255)      NOT NULL,
  `category`                   VARCHAR(64)       NOT NULL,
  `latitude`                   DECIMAL(10, 7)    NOT NULL,
  `longitude`                  DECIMAL(10, 7)    NOT NULL,
  `ai_story`                   TEXT              NULL DEFAULT NULL,
  `suggested_duration_minutes` SMALLINT UNSIGNED NOT NULL DEFAULT 30,
  `distance_from_prev_meters`  INT UNSIGNED      NOT NULL DEFAULT 0,
  `duration_from_prev_seconds` INT UNSIGNED      NOT NULL DEFAULT 0,
  `image_url`                  VARCHAR(500)      NULL DEFAULT NULL,
  `wikipedia_url`              VARCHAR(500)      NULL DEFAULT NULL,
  `created_at`                 TIMESTAMP         NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `updated_at`                 TIMESTAMP         NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  KEY `trip_stops_trip_position_index` (`trip_id`, `position`),
  KEY `trip_stops_poi_id_foreign` (`poi_id`),
  CONSTRAINT `trip_stops_trip_id_foreign`
    FOREIGN KEY (`trip_id`) REFERENCES `trips` (`id`)
    ON DELETE CASCADE ON UPDATE CASCADE,
  CONSTRAINT `trip_stops_poi_id_foreign`
    FOREIGN KEY (`poi_id`) REFERENCES `pois` (`id`)
    ON DELETE SET NULL ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- =============================================================================
-- 6. PARTAGE & INVITATIONS À VOYAGER (#2, #4, #5 - Phase 2)
-- =============================================================================

CREATE TABLE `trip_members` (
  `trip_id`      BIGINT UNSIGNED                                             NOT NULL,
  `user_id`      BIGINT UNSIGNED                                             NOT NULL,
  `invited_by`   BIGINT UNSIGNED                                             NOT NULL,
  `role`         ENUM('viewer', 'traveler')                                  NOT NULL DEFAULT 'viewer' COMMENT 'viewer = partage route (#2) ; traveler = invite a voyager (#5)',
  `status`       ENUM('pending', 'accepted', 'declined', 'revoked', 'left')  NOT NULL DEFAULT 'pending' COMMENT 'left permet a un invite de retirer le voyage de sa liste (#4)',
  `responded_at` TIMESTAMP                                                   NULL DEFAULT NULL,
  `created_at`   TIMESTAMP                                                   NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `updated_at`   TIMESTAMP                                                   NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`trip_id`, `user_id`),
  KEY `trip_members_user_status_index` (`user_id`, `status`),
  KEY `trip_members_invited_by_foreign` (`invited_by`),
  CONSTRAINT `trip_members_trip_id_foreign`
    FOREIGN KEY (`trip_id`) REFERENCES `trips` (`id`)
    ON DELETE CASCADE ON UPDATE CASCADE,
  CONSTRAINT `trip_members_user_id_foreign`
    FOREIGN KEY (`user_id`) REFERENCES `users` (`id`)
    ON DELETE CASCADE ON UPDATE CASCADE,
  CONSTRAINT `trip_members_invited_by_foreign`
    FOREIGN KEY (`invited_by`) REFERENCES `users` (`id`)
    ON DELETE CASCADE ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- =============================================================================
-- 7. ZONES À ÉVITER AVEC MOTIF (#1, #10)
-- =============================================================================

CREATE TABLE `trip_avoid_zones` (
  `id`              BIGINT UNSIGNED                                          NOT NULL AUTO_INCREMENT,
  `trip_id`         BIGINT UNSIGNED                                          NOT NULL,
  `created_by`      BIGINT UNSIGNED                                          NULL DEFAULT NULL,
  `label`           VARCHAR(150)                                             NULL DEFAULT NULL,
  `reason_category` ENUM('danger', 'roadworks', 'weather', 'traffic', 'other') NOT NULL DEFAULT 'other' COMMENT 'Motif partage avec les amis (#10)',
  `reason_details`  VARCHAR(500)                                             NULL DEFAULT NULL,
  `polygon_geojson` JSON                                                     NOT NULL COMMENT 'Polygone GeoJSON transmis a shapely & Valhalla exclude_polygons',
  `created_at`      TIMESTAMP                                                NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `updated_at`      TIMESTAMP                                                NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  KEY `trip_avoid_zones_trip_id_foreign` (`trip_id`),
  KEY `trip_avoid_zones_created_by_foreign` (`created_by`),
  CONSTRAINT `trip_avoid_zones_trip_id_foreign`
    FOREIGN KEY (`trip_id`) REFERENCES `trips` (`id`)
    ON DELETE CASCADE ON UPDATE CASCADE,
  CONSTRAINT `trip_avoid_zones_created_by_foreign`
    FOREIGN KEY (`created_by`) REFERENCES `users` (`id`)
    ON DELETE SET NULL ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- =============================================================================
-- 8. JOBS DE GÉNÉRATION IA & STREAMING SSE (#1)
-- =============================================================================

CREATE TABLE `trip_generation_jobs` (
  `id`              CHAR(36)                                                                          NOT NULL COMMENT 'UUID v4 du job SSE',
  `user_id`         BIGINT UNSIGNED                                                                   NOT NULL,
  `trip_id`         BIGINT UNSIGNED                                                                   NULL DEFAULT NULL,
  `status`          ENUM('queued', 'fetching_pois', 'llm_selecting', 'routing', 'completed', 'failed') NOT NULL DEFAULT 'queued',
  `request_payload` JSON                                                                              NOT NULL,
  `error_message`   TEXT                                                                              NULL DEFAULT NULL,
  `started_at`      TIMESTAMP                                                                         NULL DEFAULT NULL,
  `completed_at`    TIMESTAMP                                                                         NULL DEFAULT NULL,
  `created_at`      TIMESTAMP                                                                         NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  KEY `trip_generation_jobs_user_status_index` (`user_id`, `status`),
  KEY `trip_generation_jobs_trip_id_foreign` (`trip_id`),
  CONSTRAINT `trip_generation_jobs_user_id_foreign`
    FOREIGN KEY (`user_id`) REFERENCES `users` (`id`)
    ON DELETE CASCADE ON UPDATE CASCADE,
  CONSTRAINT `trip_generation_jobs_trip_id_foreign`
    FOREIGN KEY (`trip_id`) REFERENCES `trips` (`id`)
    ON DELETE SET NULL ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
```

---

## 6. Contrats d'API

### Conventions générales

* **Base URL :** `/api/v1`
* **Format :** JSON strict (`Content-Type: application/json`, `Accept: application/json`), SSE (`text/event-stream`) pour le suivi de génération, et XML (`application/gpx+xml`) pour l'export GPX.
* **Authentification :** Bearer Token opaque (`Authorization: Bearer <token>`). Les routes authentifiées requièrent un compte ayant validé son adresse e-mail (`email_verified_at IS NOT NULL`, sinon `403 Forbidden`).
* **Dates :** ISO 8601 UTC (`YYYY-MM-DDTHH:mm:ssZ`).
* **Codes HTTP standards :**
  * `200 OK`, `201 Created`, `202 Accepted` (job SSE), `204 No Content`
  * `401 Unauthorized` (token invalide/expiré)
  * `403 Forbidden` (e-mail non vérifié, accès refusé à un voyage d'un autre utilisateur)
  * `404 Not Found`
  * `409 Conflict` (ex. capacité maximale du véhicule atteinte lors d'une invitation `#5`/`#9`)
  * `422 Unprocessable Entity` (validation Pydantic v2 / Zod)
  * `503 Service Unavailable` (Ollama / Overpass / Valhalla indisponible)

---

### Phase 1 : Must Have (MVP — P0)

#### A. Authentification & Validation Email (`#11`, `#12`, `#9`)

| Méthode | Endpoint | Description | Auth |
| :--- | :--- | :--- | :--- |
| `POST` | `/auth/register` | Crée le compte et envoie le courriel de validation (`#11`) | Non |
| `POST` | `/auth/verify-email` | Valide l'adresse e-mail via le jeton reçu par courriel (`#11`) | Non |
| `POST` | `/auth/resend-verification` | Renvoie un courriel de validation (`#11`) | Non |
| `POST` | `/auth/login` | Connexion par e-mail/mot de passe + création Bearer Token appareil (`#12`) | Non |
| `POST` | `/auth/logout` | Révoque le token de l'appareil courant | Oui |
| `GET` | `/auth/me` | Profil de l'utilisateur (incluant `default_car_capacity`) | Oui |
| `PATCH` | `/auth/me` | Met à jour le profil (ex. `default_car_capacity` `_x_` pour `#9`) | Oui |

**Payload `POST /auth/register` (`201 Created`) :**
```json
{
  "name": "Kylian",
  "email": "kylian@example.com",
  "password": "Password123!",
  "default_car_capacity": 5
}
```

**Réponse `POST /auth/register` (`201 Created`) :**
```json
{
  "message": "Compte créé. Veuillez valider votre adresse e-mail grâce au courriel envoyé.",
  "user": {
    "id": 1,
    "name": "Kylian",
    "email": "kylian@example.com",
    "email_verified": false
  }
}
```

**Payload `POST /auth/verify-email` (`200 OK`) :**
```json
{
  "token": "a1b2c3d4e5f6..."
}
```

**Payload `POST /auth/login` (`200 OK`) :**
```json
{
  "email": "kylian@example.com",
  "password": "Password123!",
  "device_name": "Android Tauri"
}
```

**Réponse `POST /auth/login` (`200 OK`) :**
```json
{
  "token": "tm_9f8a7b6c5d4e3f2a1b0c9d8e7f6a5b4c3d2e1f0a",
  "user": {
    "id": 1,
    "name": "Kylian",
    "email": "kylian@example.com",
    "default_car_capacity": 5
  }
}
```

#### B. Géocodage (`Photon` proxy)

| Méthode | Endpoint | Description | Auth |
| :--- | :--- | :--- | :--- |
| `GET` | `/geo/autocomplete?q=...&lat=...&lng=...` | Autocomplétion de lieux pour départ/arrivée | Oui |
| `GET` | `/geo/reverse?lat=...&lng=...` | Géocodage inverse depuis la position GPS | Oui |

#### C. Génération d'un voyage & Streaming SSE (`#1`, `#9`)

| Méthode | Endpoint | Description | Auth |
| :--- | :--- | :--- | :--- |
| `POST` | `/trips/generate` | Lance la génération avec véhicule, distance/temps max et zones à éviter | Oui |
| `GET` | `/trips/generate/{job_id}/stream` | Flux **SSE** (`text/event-stream`) de progression jusqu'au voyage prêt | Oui |

**Payload `POST /trips/generate` (`202 Accepted`) :**
```json
{
  "transport_mode": "car",
  "car_capacity": 4,
  "start": {
    "label": "Clermont-Ferrand",
    "latitude": 45.777222,
    "longitude": 3.087025
  },
  "end": {
    "label": "Clermont-Ferrand",
    "latitude": 45.777222,
    "longitude": 3.087025
  },
  "max_distance_km": 90,
  "max_duration_minutes": 240,
  "avoid_zones": [
    {
      "label": "Zone travaux D941",
      "reason_category": "roadworks",
      "polygon_geojson": {
        "type": "Polygon",
        "coordinates": [[[2.99, 45.76], [3.01, 45.76], [3.01, 45.78], [2.99, 45.78], [2.99, 45.76]]]
      }
    }
  ]
}
```
*(Si `transport_mode` vaut `"motorcycle"`, le backend force `max_passengers = 2` ; s'il vaut `"bike"`, `max_passengers = null`.)*

**Flux `GET /trips/generate/{job_id}/stream` (`text/event-stream`) :**
```text
event: status
data: {"status":"fetching_pois","message":"Collecte des points d'intérêt hors zones évitées...","progress":25}

event: status
data: {"status":"llm_selecting","message":"Sélection de l'itinéraire par l'IA locale...","progress":55}

event: status
data: {"status":"routing","message":"Calcul du tracé Valhalla et génération des liens GPS...","progress":85}

event: completed
data: {"status":"completed","progress":100,"trip_id":14}
```

#### D. Voyages actifs, Suppression & Export GPS externe (`#4`, `#6`)

| Méthode | Endpoint | Description | Auth |
| :--- | :--- | :--- | :--- |
| `GET` | `/trips` | Liste les voyages actifs (créés ou rejoints, hors `completed`/`cancelled`/`left`) | Oui |
| `GET` | `/trips/{id}` | Détail du voyage, étapes et `external_gps_links` (`#6`) | Oui |
| `POST` | `/trips/{id}/complete` | Marque le voyage comme terminé et le retire de l'espace actif (`#4`) | Oui |
| `DELETE` | `/trips/{id}` | Créateur : annule/soft-delete le voyage ; Invité : retire de sa liste (`#4`) | Oui |
| `GET` | `/trips/{id}/export/gpx` | Télécharge le fichier `.gpx` complet (`Content-Disposition: attachment`) (`#6`) | Oui |

**Réponse `GET /trips/{id}` (`200 OK`) :**
```json
{
  "data": {
    "id": 14,
    "title": "Boucle des Volcans d'Auvergne",
    "summary": "Escapade de 3h30 autour de la Chaîne des Puys en évitant la D941.",
    "transport_mode": "car",
    "max_passengers": 4,
    "status": "planned",
    "total_distance_meters": 82400,
    "total_duration_seconds": 5940,
    "stops": [
      {
        "id": 42,
        "position": 1,
        "name": "Puy de Dôme",
        "category": "viewpoint",
        "latitude": 45.772011,
        "longitude": 2.964201,
        "ai_story": "Panorama à 360° sur la chaîne volcanique.",
        "suggested_duration_minutes": 45
      }
    ],
    "external_gps_links": {
      "gpx_download_url": "/api/v1/trips/14/export/gpx",
      "google_maps_url": "https://www.google.com/maps/dir/?api=1&origin=45.777222,3.087025&destination=45.777222,3.087025&waypoints=45.772011,2.964201&travelmode=driving",
      "waze_url": "https://waze.com/ul?ll=45.772011,2.964201&navigate=yes",
      "geo_uri": "geo:45.772011,2.964201?q=45.772011,2.964201(Puy%20de%20D%C3%B4me)"
    }
  }
}
```

---

### Phase 2 : Nice to Have (P1)

#### A. Carte app & Édition d'un voyage (`#7`, `#8`)

| Méthode | Endpoint | Description | Auth |
| :--- | :--- | :--- | :--- |
| `PATCH` | `/trips/{id}` | Modifie `title` ou change `transport_mode` avec recalcul Valhalla (`#8`) | Oui |
| `PUT` | `/trips/{id}/stops/reorder` | Modifie l'ordre des étapes et recalcule l'itinéraire (`#8`) | Oui |
| `DELETE` | `/trips/{id}/stops/{stop_id}` | Supprime un point de passage et recalcule l'itinéraire (`#8`) | Oui |
| `POST` | `/trips/{id}/stops/{stop_id}/regenerate` | Demande à Ollama de réévaluer/remplacer un point de passage (`#8`) | Oui |

*(En Phase 2, `GET /trips/{id}` inclut également `route_geojson` et `bbox` pour affichage dans MapLibre GL JS `#7`.)*

#### B. Amis (`#15`), Partage (`#2`) & Invitations à voyager (`#5`)

| Méthode | Endpoint | Description | Auth |
| :--- | :--- | :--- | :--- |
| `GET` | `/friends` | Liste les amis acceptés et demandes `pending` reçues/envoyées (`#15`) | Oui |
| `POST` | `/friends/requests` | Envoie une demande d'ami par e-mail ou identifiant (`#15`) | Oui |
| `POST` | `/friends/requests/{id}/accept` | Accepte une demande d'ami (`#15`) | Oui |
| `POST` | `/friends/requests/{id}/decline` | Refuse une demande d'ami (`#15`) | Oui |
| `DELETE` | `/friends/{user_id}` | Supprime un ami (`#15`) | Oui |
| `POST` | `/trips/{id}/share` | Partage la route en lecture (`role: viewer`) avec un ami (`#2`) | Oui |
| `DELETE` | `/trips/{id}/members/{user_id}` | Retire l'accès au voyage à un ami (`status = revoked`) (`#2`) | Oui |
| `POST` | `/trips/{id}/invitations` | Invite un ami à voyager (`role: traveler`) avec contrôle capacité (`#5`) | Oui |
| `POST` | `/trips/{id}/invitations/accept` | Accepte l'invitation à voyager (`#5`) | Oui |
| `POST` | `/trips/{id}/invitations/decline` | Refuse l'invitation à voyager (`#5`) | Oui |

**Payload `POST /trips/{id}/invitations` (`201 Created`) :**
```json
{
  "friend_user_id": 7
}
```

---

### Phase 3 : Wishlist (P2)

| Méthode | Endpoint | Description | Auth |
| :--- | :--- | :--- | :--- |
| `POST` | `/trips/{id}/avoid-zones` | Ajoute une zone à éviter dessinée sur la carte avec motif (`#10`) | Oui |
| `PATCH` | `/trips/{id}/avoid-zones/{zone_id}` | Modifie une zone à éviter ou son motif et recalcule (`#10`) | Oui |
| `DELETE` | `/trips/{id}/avoid-zones/{zone_id}` | Supprime une zone à éviter et recalcule (`#10`) | Oui |
| `GET` | `/trips/{id}/navigation-bundle` | Retourne `valhalla_response` + étapes + `bbox` pour Ferrostar/offline (`#3`, `#13`) | Oui |
| `POST` | `/trips/{id}/reroute` | Recalcule l'itinéraire depuis la position GPS courante (`#3`) | Oui |
| `GET` | `/trips?updated_after=...` | Synchronisation différentielle offline avec Soft Deletes (`#13`) | Oui |
| `POST` | `/auth/google` | Connexion ou création de compte via Google ID Token (`#14`) | Non |
| `GET` | `/trips/past-recap` | Retourne les voyages effectués il y a plus d'1 mois (`#16`) | Oui |

**Payload `POST /trips/{id}/avoid-zones` (`201 Created`, `#10`) :**
```json
{
  "label": "Col du Guéry enneigé",
  "reason_category": "weather",
  "reason_details": "Route verglacée signalée par la préfecture, dangereux à moto.",
  "polygon_geojson": {
    "type": "Polygon",
    "coordinates": [[[2.81, 45.61], [2.84, 45.61], [2.84, 45.63], [2.81, 45.63], [2.81, 45.61]]]
  }
}
```

---

### Règles métier & Exemples d'implémentation FastAPI / SQLAlchemy

#### A. Règle de capacité par mode de transport (`#9`, `#5`, `#8`)

```python
from fastapi import HTTPException, status

def resolve_max_passengers(transport_mode: str, user_car_capacity: int) -> int | None:
    if transport_mode == "car":
        return max(1, user_car_capacity)
    if transport_mode == "motorcycle":
        return 2
    if transport_mode == "bike":
        return None  # Pas de limite de voyageurs en velo
    raise ValueError(f"Mode inconnu: {transport_mode}")

def assert_seat_available(max_passengers: int | None, current_travelers_count: int) -> None:
    # current_travelers_count inclut le createur + les invites 'accepted' (ou 'pending')
    if max_passengers is not None and current_travelers_count >= max_passengers:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Capacite maximale atteinte ({max_passengers} personnes pour ce vehicule).",
        )
```

#### B. Masquage auto des voyages terminés (`#4`) et Récapitulatif à +1 mois (`#16`)

```python
from datetime import datetime, timedelta, timezone
from sqlalchemy import and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.trip import Trip
from app.models.trip_member import TripMember

async def get_active_trips(db: AsyncSession, user_id: int):
    now = datetime.now(timezone.utc)
    # Un voyage actif est 'planned' ou 'in_progress' (et non expire)
    # Les voyages 'completed', 'cancelled' ou quittes ('left') sont masques (#4)
    stmt = (
        select(Trip)
        .outerjoin(
            TripMember,
            and_(TripMember.trip_id == Trip.id, TripMember.user_id == user_id),
        )
        .where(
            Trip.deleted_at.is_(None),
            Trip.status.in_(["planned", "in_progress"]),
            or_(Trip.scheduled_end_at.is_(None), Trip.scheduled_end_at > now),
            or_(
                Trip.creator_id == user_id,
                TripMember.status == "accepted",
            ),
        )
        .order_by(Trip.updated_at.desc())
    )
    return (await db.execute(stmt)).scalars().all()

async def get_past_trips_recap(db: AsyncSession, user_id: int):
    one_month_ago = datetime.now(timezone.utc) - timedelta(days=30)
    # N apparait qu 1 mois apres la fin effective du voyage (#16)
    stmt = (
        select(Trip)
        .where(
            Trip.creator_id == user_id,
            Trip.deleted_at.is_(None),
            Trip.status == "completed",
            Trip.completed_at.is_not(None),
            Trip.completed_at <= one_month_ago,
        )
        .order_by(Trip.completed_at.desc())
    )
    return (await db.execute(stmt)).scalars().all()
```

#### C. Protection VRAM GTX 1060 (`asyncio.Semaphore(1)`)

```python
import asyncio
import httpx
from app.core.config import settings

gpu_semaphore = asyncio.Semaphore(1)

async def generate_structured_trip(prompt: str, json_schema: dict) -> dict:
    async with gpu_semaphore:
        async with httpx.AsyncClient(timeout=120.0) as client:
            resp = await client.post(
                f"{settings.OLLAMA_BASE_URL}/api/chat",
                json={
                    "model": settings.OLLAMA_MODEL,
                    "messages": [{"role": "user", "content": prompt}],
                    "format": json_schema,
                    "stream": False,
                    "options": {"temperature": 0.4},
                },
            )
            resp.raise_for_status()
            return resp.json()
```

---

## 7. Déploiement sur serveur Debian (sans Docker)

Le serveur Debian exécute tous les composants **nativement** (zéro Docker) : **Nginx**, **MariaDB**, **FastAPI (Uvicorn)** dans un environnement virtuel Python, et **Ollama** sur la **NVIDIA GTX 1060**.

### 1. Vérification de la GTX 1060 & Configuration Ollama

Vérifier la VRAM disponible (3 Go ou 6 Go) sur le serveur Debian :

```bash
nvidia-smi
```

* Si **GTX 1060 6 Go** : `OLLAMA_MODEL=qwen2.5:7b` (quantifié Q4, ~4.7 Go VRAM).
* Si **GTX 1060 3 Go** : `OLLAMA_MODEL=qwen2.5:3b` ou `llama3.2:3b` (~2.0 Go VRAM).

Override `systemd` (`deploy/systemd/ollama-override.conf`) pour limiter à 1 modèle et 1 requête simultanée en VRAM :

```ini
[Service]
Environment="OLLAMA_HOST=127.0.0.1:11434"
Environment="OLLAMA_NUM_PARALLEL=1"
Environment="OLLAMA_MAX_LOADED_MODELS=1"
```

### 2. Base de données MariaDB (native)

```sql
CREATE DATABASE tripmaker CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE USER 'tripmaker_user'@'127.0.0.1' IDENTIFIED BY 'MOT_DE_PASSE_FORT';
GRANT ALL PRIVILEGES ON tripmaker.* TO 'tripmaker_user'@'127.0.0.1';
FLUSH PRIVILEGES;
```

### 3. Service systemd FastAPI (`deploy/systemd/tripmaker-api.service`)

```ini
[Unit]
Description=TripMaker FastAPI Backend
After=network.target mariadb.service ollama.service

[Service]
User=www-data
Group=www-data
WorkingDirectory=/var/www/tripmaker/backend
EnvironmentFile=/var/www/tripmaker/backend/.env
ExecStart=/var/www/tripmaker/backend/.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000 --workers 2
Restart=always
RestartSec=3

[Install]
WantedBy=multi-user.target
```

### 4. Configuration Nginx (`deploy/nginx/tripmaker.conf`)

```nginx
server {
    listen 80;
    server_name tripmaker.exemple.fr;

    root /var/www/tripmaker/frontend/dist;
    index index.html;

    location / {
        try_files $uri $uri/ /index.html;
    }

    # Flux Server-Sent Events (SSE) : buffering desactive
    location ~ ^/api/v1/trips/generate/.+/stream$ {
        proxy_pass http://127.0.0.1:8000;
        proxy_http_version 1.1;
        proxy_set_header Connection "";
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_buffering off;
        proxy_cache off;
        proxy_read_timeout 300s;
    }

    location /api/ {
        proxy_pass http://127.0.0.1:8000;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}
```
*(Activer HTTPS via `sudo certbot --nginx -d tripmaker.exemple.fr`.)*

### 5. Variables `.env` (`deploy/.env.example`)

```ini
DATABASE_URL=mysql+asyncmy://tripmaker_user:MOT_DE_PASSE_FORT@127.0.0.1:3306/tripmaker
OLLAMA_BASE_URL=http://127.0.0.1:11434
OLLAMA_MODEL=qwen2.5:3b
VALHALLA_URL=https://valhalla1.openstreetmap.de

# Envoi des courriels de validation de compte (#11)
SMTP_HOST=smtp.exemple.fr
SMTP_PORT=587
SMTP_USER=noreply@tripmaker.exemple.fr
SMTP_PASSWORD=MOT_DE_PASSE_SMTP
SMTP_FROM=TripMaker <noreply@tripmaker.exemple.fr>
FRONTEND_URL=https://tripmaker.exemple.fr

# Phase 3 : Google OAuth (#14)
GOOGLE_CLIENT_ID=
```
