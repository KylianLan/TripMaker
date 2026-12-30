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
  `llm_provider`         VARCHAR(32)      NULL DEFAULT NULL COMMENT 'Fournisseur LLM choisi par l utilisateur (ollama, gemini, grok, groq, openai, custom)',
  `llm_model`            VARCHAR(120)     NULL DEFAULT NULL COMMENT 'Modele LLM optionnel',
  `llm_api_key`          VARCHAR(512)     NULL DEFAULT NULL COMMENT 'Cle API LLM optionnelle',
  `llm_base_url`         VARCHAR(255)     NULL DEFAULT NULL COMMENT 'URL de base compatible OpenAI optionnelle',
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
  `themes_json`            JSON                                               NULL DEFAULT NULL COMMENT 'Themes selectionnes (forest, countryside, big_cities, small_towns, villages, sea, mountains, heritage, lakes_rivers)',
  `avoid_highways`         TINYINT(1)                                         NOT NULL DEFAULT 0 COMMENT 'Eviter les autoroutes',
  `avoid_tolls`            TINYINT(1)                                         NOT NULL DEFAULT 0 COMMENT 'Eviter les peages',
  `start_label`            VARCHAR(255)                                       NOT NULL,
  `start_lat`              DECIMAL(10, 7)                                     NOT NULL,
  `start_lng`              DECIMAL(10, 7)                                     NOT NULL,
  `end_label`              VARCHAR(255)                                       NOT NULL,
  `end_lat`                DECIMAL(10, 7)                                     NOT NULL,
  `end_lng`                DECIMAL(10, 7)                                     NOT NULL,
  `max_distance_meters`    INT UNSIGNED                                       NOT NULL COMMENT 'Distance maximale demandee (#1)',
  `max_duration_seconds`   INT UNSIGNED                                       NULL DEFAULT NULL COMMENT 'Temps maximum demande (optionnel) (#1)',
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
