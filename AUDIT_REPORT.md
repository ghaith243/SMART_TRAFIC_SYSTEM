# Audit complet – SMART_TRAFFIC_SYSTEM

Date : 19 octobre 2026 · Code audité : commit `3df1d90` (`main`) · Corrections : arbre de travail non commité
(57 fichiers modifiés, +1 500 / −1 860 lignes), livré en deux passes : remédiation, puis version de production.

Méthode : défauts reproduits sur le code committé (worktree de `3df1d90`), corrections, tests automatisés,
puis **pile complète `docker compose up --build` reconstruite de zéro** (7 services) testée depuis un navigateur
Chromium réel à travers le proxy HTTPS : connexion/déconnexion, navigation déconnectée, tous les boutons avec et
sans données, abus volontaires, panne du backend, console du navigateur, journaux de chaque service et recherche
de secrets dans ces journaux. Rien n'a été commité ni poussé ; aucune base existante ni identifiant touché.

## A. Vue d'ensemble du projet

| Élément | Constat |
|---|---|
| Objectif | Supervision du trafic : caméras analysées par YOLO (comptage, occupation), métriques en série temporelle, itinéraire A* pondéré par la congestion, chatbot français, interface admin (routes, caméras, utilisateurs) et carte usager. |
| Backend | FastAPI + SQLAlchemy 2 + Pydantic 2 (routeurs `routes`, `cameras`, `video_stream`, `auth`, `map`, `users`, `chatbot`), uvicorn non-root. |
| Données | TimescaleDB 2.11 / PostgreSQL 14 (hypertable `traffic_metrics`), Redis 7 (images live, limitation de débit, tokens révoqués). |
| Workers | `camera_worker` (OpenCV + YOLOv8, 1 mesure/s/caméra), `prediction_worker` (prédictions + purge de rétention). |
| Frontend | Dash 3.4 + dash-leaflet 1.1, gunicorn non-root, session en cookie HttpOnly. |
| Exposition | Caddy : TLS automatique, `/` → frontend, `/api/*` → backend ; seuls 80/443 sont publiés. |
| Auth / rôles | JWT HS256 (60 min, révocable), rôles `admin`/`user`, inscription libre = `user`. Pas de multi-tenant. |
| Externe | Tuiles OpenStreetMap et géocodage Nominatim (depuis le serveur Dash, avec cache). |
| Qualité | 107 tests automatisés, lint, CI GitHub Actions, README, `.env.example`, script de sauvegarde. |

## B. Résumé exécutif

Au départ l'application ne démarrait pas sur une installation neuve, n'enregistrait aucune métrique dès que le
trafic devenait dense, et n'avait **aucune authentification côté serveur** (n'importe qui pouvait supprimer des
routes, lire les e-mails des utilisateurs ou `/etc/passwd` via le flux vidéo). Les mots de passe étaient en SHA-256
simple et un token créé hors UTC expirait immédiatement.

Version finale : 4 P0, 5 P1 et une trentaine de points P2/P3 fermés, puis tout ce qui restait ouvert après la
première passe a été traité : migration Dash 3 (Flask/Werkzeug corrigés), token sorti du navigateur (cookie
HttpOnly + révocation), reverse proxy TLS, suppression de RabbitMQ et d'Alembic (inutilisés), conteneurs
non-root, limites de taille des requêtes, journaux propres et sans secret, mot de passe ≥ 8 caractères,
rétention des données. **107 tests verts**, dont 15 en navigateur réel sur la pile complète, 0 erreur dans les
journaux, 0 secret dans les journaux, `pip-audit` sans vulnérabilité connue sur les images backend et frontend.

## C. Audit de sécurité

| Sévérité | Composant | Vulnérabilité | Évidence | Correction | Statut |
|---|---|---|---|---|---|
| P0 | API | Aucune autorisation sur les écritures et la liste des utilisateurs | baseline : `POST /routes` → 201, `GET /users` → 200, `DELETE` → 204 anonymes | Bearer JWT, rôle relu en base, `require_admin` sur toutes les écritures | Corrigé – `test_authorization.py` |
| P0 | `video_stream.py` | Traversée de chemin (`/etc/passwd` servi) | baseline : `root:x:0:0:` renvoyé | Résolution confinée au dossier vidéos | Corrigé – `test_http_hardening.py` |
| P0 | `security.py` | Hachage SHA-256 salé (rapide) | baseline | PBKDF2-HMAC-SHA256 600 000 itérations, migration transparente | Corrigé – `test_auth.py` |
| P0 | `settings.py` | Secret JWT par défaut committé ; token de **0 min** hors UTC | baseline `TZ=Africa/Tunis` : « -0 min » | Secret aléatoire + avertissement, horodatage UTC | Corrigé – test fuseau horaire |
| P1 | `auth.py` | Aucune protection brute force | code | Compteur atomique par (compte, adresse client) + garde-fou par adresse ; adresse réelle transmise par le proxy et le frontend (`TRUSTED_PROXIES`) ; un attaquant ne peut pas verrouiller une victime depuis ailleurs | Corrigé – `test_rate_limit.py` (9 tests) |
| P1 | Session navigateur | Token dans `localStorage` (vol par XSS), rôle non vérifié, pas d'expiration | code | Cookie `HttpOnly; Secure; SameSite=Lax`, routage vérifié côté serveur, expiration automatique, révocation à la déconnexion (`POST /auth/logout`) | Corrigé – `test_dash_callbacks.py`, `test_auth.py` |
| P1 | Frontend | Serveur de dev Flask `debug=True` sur `0.0.0.0` | code | gunicorn, non-root, `MAX_CONTENT_LENGTH`, garde sur les payloads de callbacks inconnus | Corrigé |
| P1 | Déploiement | Secrets en clair dans compose, DB/Redis exposés, pas de TLS | fichiers | `.env`, aucun port interne publié, Caddy TLS, HSTS, `-Server` | Corrigé – vérifié via `https://proxy` |
| P1 | Dépendances frontend | Flask 3.0.3 / Werkzeug 3.0.6 avec avis publiés, figés par Dash 2.18 | pip-audit | Dash 3.4.0, Flask 3.1.3, Werkzeug 3.1.9, requests 2.33.0 | Corrigé – `pip-audit` image frontend : 0 |
| P2 | Schémas | Entrées sans limites (texte, lat/lon, message), identifiants avec `/` | code | Bornes et motifs Pydantic ; corps > 1 Mo refusé (413) avant analyse ; NUL dans l'URL/corps → 400 (au lieu de 500) | Corrigé – 20 cas de validation |
| P2 | En-têtes HTTP | Aucun en-tête de sécurité | réponses | `nosniff`, `X-Frame-Options`, `Referrer-Policy`, `Permissions-Policy`, `Cache-Control: no-store` sur `/auth` et `/users`, SRI sur Leaflet | Corrigé |
| P2 | Worker | Un admin pouvait pointer le worker sur n'importe quel fichier du hôte | code | Sources locales confinées au dossier vidéos | Corrigé – `test_units.py` |
| P2 | Chatbot | Un fragment d'une lettre (« r ») faisait correspondre une caméra | reproduit sur la pile | Jetons < 3 caractères ignorés | Corrigé – `test_map_chat.py` |
| P3 | Journaux | `check_redis.py` imprimait l'URL Redis avec mot de passe ; `print` partout | code | `logging` partout, URL masquée ; aucune URL de connexion, token ou cookie dans les journaux (vérifié) | Corrigé |
| P3 | Mot de passe | Minimum 6 caractères | code | Minimum 8, maximum 1024 (les longues phrases restent acceptées) | Corrigé |

Vérifié sans correction nécessaire : pas d'injection SQL (ORM paramétré), pas de sink XSS dans Dash (un nom de route
`<img src=x onerror=…>` s'affiche comme texte – test navigateur), CORS limité, `UserRead` sans hachage, aucun
secret réel dans l'historique Git.

Risques résiduels : Nominatim est un service externe (quota 1 req/s, cache local ajouté) ; le verrouillage par
(compte, adresse) ne couvre pas un attaquant distribué ; pas de MFA ; Swagger désactivé par défaut (`API_DOCS_ENABLED`).

## D. Audit de performance

Environnement : Docker Desktop sur Apple Silicon, conteneurs `python:3.12-slim`, TimescaleDB 2.11.2-pg14,
requêtes séquentielles (5 échauffements + 40 mesures), même SQLAlchemy 2.0.55 dans les deux séries. Jeu de données
synthétique : **10 404 nœuds, 20 604 arêtes, 500 000 mesures** sur 5 routes / 28 h.

| Composant | Avant (`3df1d90`) | Après | Gain |
|---|---|---|---|
| `POST /map/path` (distance) p50 / p95 | 179,9 / 212,8 ms | 12,7 / 13,0 ms | ×14 |
| `POST /map/path` (congestion) p50 / p95 | 197,4 / 222,7 ms | 12,5 / 12,8 ms | ×16 |
| `POST /chat/ask` p50 / p95 | 54,9 / 66,8 ms | 2,4 / 2,5 ms | ×23 |
| Requête « dernière mesure par route » | 22,8 ms | 0,8 ms (fenêtre 15 min) | ×28 |
| Recherche métriques par `camera_id` | 16,6 ms (seq scan) | 0,02 ms (index) | ×800 |
| `GET /map/nearest`, `GET /routes/` | ~1 ms | ~1 ms | inchangé |
| Page carte usager via proxy HTTPS (Chromium) | – | DOMContentLoaded 226 ms, 64 requêtes, 2,6 Mo (gzip Caddy) | – |

Causes racines : graphe rechargé en objets ORM à chaque requête → `graph_cache.py` (chargement par colonnes,
cache 60 s, invalidation à la suppression d'une route, rechargement anticipé pour un nœud inconnu) ; facteurs de
congestion limités à `CONGESTION_WINDOW_MINUTES`. Non mesuré : concurrence, Lighthouse, débit YOLO (fonctionnel :
~7 images/s avec `yolov8n` sur CPU arm64).

## E. Qualité du code et architecture

- Supprimé : RabbitMQ (publié sans consommateur), Alembic (migrations vides), `frontend/utils.py`, sidebar
  usager inutilisée, bouton plein écran caché par CSS, stores d'authentification, doublons de code (graphe ×3,
  blocs du chatbot, réponses caméra), `first_annotated.jpg`, doublon `static/videos/` (24 Mo).
- Ajouté : `services/graph_cache.py`, `utils/rate_limit.py`, `utils/clock.py`, `utils/text.py`, `middleware.py`
  (en-têtes, taille des corps, NUL), `logging_config.py`, `workers/sources.py`, `api/deps.py`.
- Fiabilité : suppressions en une transaction ; worker en thread principal (redémarré par Docker en cas de
  plantage), caméra supprimée en cours de flux détectée et arrêtée proprement (observé dans les journaux de la pile,
  corrigé, revérifié : 0 erreur), rafraîchissement DB protégé, `init_db` idempotent appelé aussi par l'API.
- Reste : `callbacks.py` ≈ 2 800 lignes dans un module ; datetimes naïfs (cohérents, `utcnow()` centralisé).

## F. Base de données

- FK `vehicle_detections → traffic_metrics` supprimée (impossible sur une hypertable ; retirée aussi des bases existantes).
- Index ajoutés et créés sur les bases existantes : `cameras.route_id`, `traffic_metrics.camera_id`,
  `traffic_incidents.route_id`, `traffic_predictions (route_id, horizon_minutes, prediction_time)`, `road_edges` (×3),
  `vehicle_detections (route_id, metric_timestamp)`.
- Rétention : `METRICS_RETENTION_DAYS` (30 dans `.env.example`, politique TimescaleDB + purge des détections par le
  predictor ; 0 retire la politique).
- URL de connexion construite à partir de `POSTGRES_*` (mots de passe avec caractères spéciaux testés : `Str0ng#p@ss!w:rd/`).
- Reste : image TimescaleDB 2.11/PG14 ancienne (changer de version majeure demande un dump/restore du volume).

## G. Frontend et UI/UX

- Dash 3.4 + dash-leaflet 1.1 : parcours admin et usager vérifiés en navigateur (captures `hardening-*.png`).
- Vérifié en navigateur réel sur la pile complète : navigation déconnectée sur 11 chemins (rien de privé affiché,
  callbacks admin muets), tous les boutons admin sans puis avec données (menu, profil, recherche, pagination,
  fenêtres ajout/modif/suppression, annulation, validation vide, erreur API lisible), tous les boutons usager
  (recherche vide, itinéraire, inversion, « Your location » refusé, chatbot vide / inconnu / trop long), abus
  (corps 2 Mo → 413, JSON cassé, callback inconnu → 400 silencieux, traversée, NUL, 404), panne backend (message
  « Cannot reach the server », reprise automatique), **0 erreur console** sur tous ces parcours.
- Corrections UI : « Ч- » → « × », `title` sur les boutons icône, 0 affiché pour lanes/length, messages d'erreur sans
  URL interne, carte qui ne se recentre plus toute seule (mais se recentre bien après une recherche/un échange),
  trajet recalculé après inversion (routes à sens unique), flux MJPEG uniquement sur la page caméras.
- Non audité : contraste et lecteur d'écran (pas d'outil axe/Lighthouse).

## H. Fichiers modifiés (principaux)

- Backend : `api/{auth,deps,cameras,chatbot,map,routes,users,video_stream}.py`, `services/graph_cache.py`,
  `utils/{rate_limit,security,text,clock}.py`, `middleware.py`, `logging_config.py`, `models.py`, `init_db.py`,
  `main.py`, `config/settings.py`, `schemas/*`, `workers/{camera_worker,prediction_worker,sources}.py`,
  `analysis/yolo_detector.py`, `scripts/check_redis.py`, `Dockerfile`, `Dockerfile.worker`, `requirements_*.txt`.
- Frontend : `app.py`, `callbacks.py`, `layouts.py`, `config.py`, `Dockerfile`, `requirements_fe.txt`.
- Déploiement : `docker-compose.yml`, `proxy/Caddyfile`, `.env.example`, `scripts/backup_db.sh`,
  `.github/workflows/ci.yml`, `.dockerignore` ×2, `README.md`, `requirements-dev.txt`, `pytest.ini`.
- Tests : `tests/` (7 modules backend, `tests/frontend/test_dash_callbacks.py`, `tests/e2e/test_browser.py`,
  `tests/e2e/test_hardening.py`).
- Supprimés : `alembic/`, `alembic.ini`, `backend/messaging/`, `frontend/utils.py`, `first_annotated.jpg`, `static/videos/`.

## I. Résultats des tests

| Suite | Résultat | Détail |
|---|---|---|
| Backend API + unitaires (`tests/*.py`) | **PASS** – 92/92 | base jetable ; `-W error::DeprecationWarning` pour notre code |
| Callbacks Dash par HTTP (`tests/frontend`) | **PASS** – 7/7 | cookie HttpOnly, garde de routage, expiration, CRUD, déconnexion |
| Navigateur Chromium – parcours (`test_browser.py`) | **PASS** – 3/3 | login, admin, usager |
| Navigateur Chromium – durcissement (`test_hardening.py`) | **PASS** – 5/5 | déconnecté, tous les boutons, abus, panne backend |
| Lint `pyflakes` | **PASS** | backend, tests, frontend |
| Pile complète `docker compose up --build` (7 services) | **PASS** | tous `healthy`, uid 1000 partout, worker à ~7 images/s, predictor actif |
| Journaux de la pile | **PASS** | 0 traceback / erreur / avertissement applicatif ; 0 mot de passe, secret JWT, token, cookie ou URL de connexion |
| `pip-audit` images backend / frontend | **PASS** | aucune vulnérabilité connue |
| `pip-audit` image worker | **PASS (partiel)** | tout est audité sauf `torch 2.9.1+cpu` (roue hors PyPI, non auditable) |
| Workflow GitHub Actions | **NOT RUN** | fichier fourni, non exécutable localement |
| Charge concurrente, Lighthouse, accessibilité outillée | **NOT RUN** | hors environnement disponible |

Total : **107 tests exécutés, 107 réussis**. Les 15 tests frontend/navigateur ont tourné à la fois contre une
pile interne (http) et contre la pile compose complète via Caddy (https).

## J. Points non résolus

- Image TimescaleDB 2.11.2-pg14 datée : migration vers PG16/17 à planifier (dump/restore).
- Pas de supervision ni d'alerte (healthchecks Docker seulement) ; sauvegardes manuelles (`scripts/backup_db.sh`).
- Nominatim : dépendance externe avec quota ; prévoir un géocodeur propre si l'usage grandit.
- `callbacks.py` reste un gros module ; découpage par page souhaitable.
- Accessibilité non mesurée outillée.
- Certificat `localhost` auto-signé : avertissement navigateur en local (normal) ; en production, mettre un domaine
  dans `SITE_ADDRESS` pour Let's Encrypt.

## K. Notes (sur 10)

| Domaine | Note | Justification |
|---|---|---|
| Sécurité | 8 | Autorisation, cookie HttpOnly, révocation, TLS, en-têtes, limites, deps à jour ; pas de MFA |
| Authentification | 8 | PBKDF2, expiration/révocation, verrouillage par compte et adresse |
| Autorisation | 8 | Rôle relu en base, testé endpoint par endpoint |
| Performance backend | 8 | ×14–×23 mesurés ; concurrence non testée |
| Performance base de données | 7 | Index, fenêtre, rétention ; version PG datée |
| Performance frontend | 7 | Flux limités, gzip, 1 A* par recherche ; bundles Dash 2,6 Mo |
| Qualité du code | 7 | Doublons/code mort retirés, 107 tests ; frontend monolithique |
| Architecture | 7 | Proxy unique, services non-root, broker inutile retiré |
| Maintenabilité | 8 | Tests, CI, README, `.env.example`, variables documentées |
| UI/UX | 7 | Parcours et messages vérifiés en navigateur ; accessibilité non outillée |
| Fiabilité | 8 | Transactions, workers relançables, panne backend gérée, journaux propres |
| Qualité globale | 8 | |

## L. Décision de préparation

- SECURITY : **PASS** (avec `SITE_ADDRESS` réel et `.env` renseigné)
- PERFORMANCE : **PASS**
- CODE QUALITY : **PASS**
- ARCHITECTURE : **PASS**
- FUNCTIONAL REGRESSIONS : **PASS** (107/107, pile complète en navigateur)
- RELEASE READINESS : **READY** – sous réserve de la check-list ci-dessous.

Check-list de mise en production
1. `cp .env.example .env` : `POSTGRES_PASSWORD`, `JWT_SECRET_KEY`, `ADMIN_*`, `SITE_ADDRESS` (domaine public) ; libérer les ports 80/443.
2. `docker compose build && docker compose up -d`, puis `docker compose ps` (tout `healthy`) et `docker compose logs -f`.
3. Vérifier https://<domaine>/, se connecter avec le compte admin, créer une caméra, voir le flux annoté.
4. Programmer `scripts/backup_db.sh` (cron) et une supervision des healthchecks.
5. Activer la CI (push) et relancer `pip-audit` régulièrement.
