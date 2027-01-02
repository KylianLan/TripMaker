# Arborescence et rôle des fichiers — TripMaker

Ce document décrit l'organisation du dépôt pour permettre aux agents de s'orienter rapidement sans re-scanner l'ensemble du projet.

## Racine

- `backend/` : API backend Python (FastAPI, SQLAlchemy, Alembic).
- `frontend/` : Application frontend Vue 3 + TypeScript + Vite, empaquetée pour Android/desktop via Tauri 2 (`src-tauri/`).
- `deploy/` : Configuration de déploiement (Nginx, scripts serveur, unités systemd).
- `scripts/` : Scripts utilitaires locaux (`android-env.sh` pour configurer `JAVA_HOME`, `ANDROID_HOME`, `NDK_HOME` et `PATH` ; `icon.svg`).
- `specs/` : Spécifications techniques (`00-Architecture.md`, `01-Live-Map.md`), contrat OpenAPI (`specs/api/openapi.json`) et schéma SQL (`specs/database/schema.sql`).
- `docker-compose.yml` / `docker-compose.gpu.yml` : Orchestration Docker locale (avec override GPU).
- `.env.example` : Modèle des variables d'environnement.
- `.agents/rules/` : Règles et guides chargés par les agents (`auto-commit.md`, `project-structure.md`).

## Backend (`backend/`)

- `app/main.py` : Point d'entrée de l'application FastAPI.
- `app/cli.py` : Commandes CLI backend.
- `app/api/` : Routes / endpoints HTTP.
- `app/core/` : Configuration, sécurité et utilitaires centraux.
- `app/models/` : Modèles ORM SQLAlchemy.
- `app/schemas/` : Schémas Pydantic (requêtes / réponses).
- `app/services/` : Logique métier.
- `alembic/` : Migrations de base de données (`alembic.ini`, `env.py`, `versions/`, `sql/`).
- `tests/` : Tests `unit/` et `integration/`.
- `Dockerfile`, `entrypoint.sh`, `pyproject.toml`, `requirements.txt` : Build, exécution et dépendances Python.

## Frontend (`frontend/`)

- `src/main.ts`, `src/App.vue`, `src/env.d.ts` : Point d'entrée et racine Vue 3.
- `src/api/` : Clients HTTP vers le backend.
- `src/assets/` : Ressources statiques importées (styles, images).
- `src/components/` : Composants Vue réutilisables.
- `src/composables/` : Logique réactive partagée (composables Vue).
- `src/layouts/` : Gabarits de pages.
- `src/native/` : Adaptateurs / ponts vers les fonctionnalités natives (Tauri).
- `src/router/` : Configuration de `vue-router`.
- `src/schemas/` : Schémas de validation (`zod` / `vee-validate`).
- `src/stores/` : Stores d'état global Pinia.
- `src/types/` : Types TypeScript partagés.
- `src/utils/` : Fonctions utilitaires pures.
- `src/views/` : Pages / vues principales.
- `public/` : Fichiers servis tels quels (`favicon.svg`, `fonts/`).
- `package.json`, `vite.config.ts`, `tsconfig.json`, `index.html`, `Dockerfile`, `nginx.conf` : Configuration build et conteneurisation frontend.

## Mobile / Tauri (`frontend/src-tauri/`)

- `src/` : Code Rust de l'application Tauri.
- `Cargo.toml`, `Cargo.lock`, `build.rs` : Dépendances et script de build Rust.
- `tauri.conf.json`, `tauri.android.conf.json` : Configuration Tauri (commune et spécifique Android).
- `capabilities/` : Permissions et capacités Tauri 2.
- `icons/` : Icônes d'application multi-plateformes.
- `gen/android/` : Projet Gradle Android généré par Tauri (inclut `gradlew`, `app/`, `build.gradle.kts`).
  - L'APK debug universel est généré dans `frontend/src-tauri/gen/android/app/build/outputs/apk/universal/debug/app-universal-debug.apk`.

## Commandes courantes (Android)

```bash
source scripts/android-env.sh
cd frontend && npm install
npx tauri android build --debug --apk
/home/kylian/Android/Sdk/platform-tools/adb install -r src-tauri/gen/android/app/build/outputs/apk/universal/debug/app-universal-debug.apk
```
