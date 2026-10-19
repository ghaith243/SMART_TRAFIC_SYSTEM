# Smart Traffic System – Guide d'utilisation

Dernière mise à jour : 19 octobre 2026. Ce guide s'adresse à quelqu'un qui reprend le projet pour l'installer,
l'utiliser et l'adapter (projet universitaire, démonstration).

## 1. Présentation

Smart Traffic System est une plateforme de supervision du trafic routier : des caméras (fichiers vidéo ou flux
RTSP/HTTP) sont analysées par un détecteur YOLOv8 qui compte les véhicules et mesure l'occupation de la chaussée,
les mesures sont stockées en série temporelle, un algorithme A* calcule des itinéraires qui évitent la congestion,
et un chatbot en français répond aux questions du type « de A à B, y a-t-il un bouchon ? ». Deux interfaces web :
une interface admin (routes, caméras, utilisateurs, flux vidéo annotés en direct) et une carte pour les usagers
(recherche d'adresse, itinéraire, caméras, assistant).

Le projet tourne entièrement avec Docker Compose sur un portable (Linux, macOS Intel ou Apple Silicon, Windows avec
Docker Desktop) ; aucun GPU n'est nécessaire.

| Brique | Technologie | Rôle |
| --- | --- | --- |
| Backend | Python 3.12, FastAPI, SQLAlchemy 2, Pydantic 2 | API REST (`/api`), authentification JWT, itinéraire, chatbot |
| Base de données | TimescaleDB 2.11 (PostgreSQL 14) | Routes, caméras, utilisateurs, graphe routier ; `traffic_metrics` est une hypertable |
| Cache | Redis 7 | Dernière image et mesure de chaque caméra, limitation de débit, tokens révoqués |
| Worker vidéo | OpenCV + Ultralytics YOLOv8 (CPU) | Lit chaque caméra active, détecte les véhicules, écrit 1 mesure/s et l'image annotée |
| Prédicteur | Python | Prédit la congestion à 5, 10 et 15 min (régression linéaire), purge les données anciennes |
| Frontend | Dash 3.4, dash-leaflet, gunicorn | Interfaces admin et usager |
| Proxy | Caddy 2 | HTTPS automatique, `/` → frontend, `/api/*` → backend ; seul service exposé (80/443) |

```
Navigateur ──https://localhost──▶ Proxy Caddy ──/──▶ Frontend Dash ──appels internes──▶ Backend FastAPI
                                       └─/api─────────────────────────────────────────▶ Backend FastAPI
Backend ──SQL──▶ TimescaleDB        Backend ──cache, tokens──▶ Redis
Worker YOLO ──mesures 1/s──▶ TimescaleDB    Worker YOLO ──images annotées──▶ Redis
Prédicteur ──prédictions──▶ TimescaleDB
```

## 2. Installation (Docker)

Compter 10 à 20 minutes la première fois : l'image du worker télécharge PyTorch et Ultralytics (≈ 2 Go).

Prérequis : Git, Docker Desktop (ou Docker Engine + Compose v2.24+), 8 Go de RAM libres, ports 80 et 443 libres,
accès Internet au premier démarrage (poids YOLO et tuiles de carte).

1. Récupérer le code : `git clone https://github.com/labidizeineb/SMART_TRAFFIC_SYSTEM.git && cd SMART_TRAFFIC_SYSTEM`
2. Créer la configuration : `cp .env.example .env`, puis éditer `.env` :
   - `POSTGRES_PASSWORD` : un mot de passe pour la base (caractères spéciaux acceptés).
   - `JWT_SECRET_KEY` : `python3 -c "import secrets; print(secrets.token_urlsafe(48))"` (sinon les utilisateurs sont déconnectés à chaque redémarrage).
   - `ADMIN_USERNAME`, `ADMIN_EMAIL`, `ADMIN_PASSWORD` (8 caractères minimum) : compte administrateur créé au premier démarrage. L'inscription depuis le site ne crée que des comptes « user ».
   - `SITE_ADDRESS` : `localhost` sur un portable (certificat auto-signé) ; un nom de domaine public donne un certificat Let's Encrypt automatiquement.
   - `YOLO_MODEL_PATH=yolov8n.pt` est conseillé sur un portable sans GPU.
3. Construire et démarrer : `docker compose build` puis `docker compose up -d`.
4. Vérifier : `docker compose ps` (services `healthy`/`running`) ; `docker compose logs -f worker` montre le téléchargement du modèle puis des lignes `OK <camera>`.
5. Ouvrir https://localhost et accepter l'avertissement du certificat (une fois). `https://localhost/api/health` répond `{"status":"ok"}`.

Commandes utiles : `docker compose logs -f backend frontend worker`, `docker compose down` (les données restent dans
les volumes), `docker compose down -v` (supprime les données), `sh scripts/backup_db.sh` (sauvegarde `pg_dump`).

Sans Docker (développement) : PostgreSQL/TimescaleDB + Redis, exporter `DATABASE_URL` et `REDIS_URL`, puis
`pip install -r backend/requirements_api.txt` et `uvicorn backend.main:app --reload` ; dans `frontend/`,
`pip install -r requirements_fe.txt` puis `API_PUBLIC_URL=http://localhost:8000 COOKIE_SECURE=false python app.py`.
Le worker demande en plus `backend/requirements_worker.txt` (PyTorch CPU).

## 3. Prise en main

1. Connexion admin : https://localhost/admin/login avec `ADMIN_EMAIL` / `ADMIN_PASSWORD`. L'admin arrive sur **Routes**.
2. Créer une route : **Add Route** → identifiant (lettres, chiffres, espace, `.`, `-` ; ex. `R1`), nom, longueur, voies, description.
3. Créer une caméra : page **Cameras**, tuile **+** → code (ex. `cam1`), nom, identifiant de route, type et source :
   - `local` + `cam1_day.mp4` : vidéos de démonstration dans `backend/static/videos/` (`cam1_day.mp4`, `cam1_night.mp4`, `cam2_highway.mp4`, `cam3_city_center.mp4`, `default_traffic.mp4`). Pour vos vidéos, copiez-les dans ce dossier avant `docker compose build` ; seuls les fichiers de ce dossier sont acceptés.
   - `rtsp` ou `http` + l'URL du flux d'une vraie caméra.
   - Latitude/longitude : position sur la carte (Tunis par défaut : ~36.80, ~10.18) ; **Active** = le worker la traite.
4. Dans la minute, la tuile affiche l'image annotée, le nombre de véhicules et le niveau (`low`, `medium`, `high`, `critical`). Les mesures s'accumulent dans `traffic_metrics` (1/s) ; les détections individuelles ne sont stockées qu'en `high`/`critical`.
5. Page **Users** : comptes « user » inscrits. Pas de création d'admin dans l'interface : c'est `ADMIN_*` dans `.env`.
6. Interface usager : https://localhost/signup puis https://localhost/login. Carte avec les caméras (clic = flux), recherche d'adresse (Nominatim), **Directions** pour un itinéraire (bleu = plus court, violet pointillé = avec congestion ; il faut un graphe routier, section 4), et l'assistant (bulle en bas à droite).

Questions comprises par l'assistant : `trafic sur la route R1 maintenant`, `trafic sur la route R1 dans 15 min`,
`de Place Alpha a Place Delta, est-ce qu'il y a un bouchon ?`, `trajet de Avenue X vers Avenue Y`,
`est-ce qu'il y a du trafic a la rue khaznadar ?`.

La session dure 60 minutes (`JWT_EXPIRE_MINUTES`) ; la déconnexion révoque le token immédiatement.

## 4. Graphe routier et itinéraires

L'itinéraire a besoin de `road_nodes` et `road_edges` ; la base est vide au départ. Scripts à lancer avec
`docker compose exec backend python -m backend.scripts.<script> <options>` :

| Script | Ce qu'il fait | Options |
| --- | --- | --- |
| `build_edges_from_cameras` | Un nœud par caméra géolocalisée, arêtes entre caméras d'une même route et entre routes voisines (< 1 200 m) | `--link-threshold-m 1200` |
| `import_osm_roads` | Importe un export OpenStreetMap (`.osm` XML) en respectant les sens uniques ; lancer ensuite `assign_edge_routes` | `--file chemin.osm` (copier le fichier dans le conteneur : `docker compose cp quartier.osm backend:/tmp/`), `--clear`, `--prefix OSM` |
| `generate_road_grid` | Grille régulière de nœuds dans un rectangle (tests, démos) | `--min-lat --max-lat --min-lon --max-lon`, `--spacing-m 250`, `--clear`, `--use-camera-routes` |
| `assign_edge_routes` | Donne à chaque arête la route de la caméra la plus proche | `--clear`, `--max-distance-m 0` |

Exemple (Tunis) : `docker compose exec backend python -m backend.scripts.generate_road_grid --min-lat 36.78 --max-lat 36.84 --min-lon 10.15 --max-lon 10.22 --spacing-m 250 --use-camera-routes`

Calcul : A* avec coût = longueur × facteur de congestion de la route (`1 + score × 3`, dernière mesure de moins de
`CONGESTION_WINDOW_MINUTES` = 15 min). `use_congestion=false` donne le plus court chemin. Le graphe est gardé en
mémoire 60 s (`GRAPH_CACHE_TTL_SEC`).

Niveau de congestion (`backend/analysis/metrics_builder.py`) : score = 0,55 × véhicules/30 + 0,45 × occupation/0,22 ;
`low` < 0,25 ≤ `medium` < 0,50 ≤ `high` < 0,75 ≤ `critical`. Premières constantes à ajuster pour vos vidéos.

## 5. Référence de l'API REST

Base : `https://localhost/api` (ou `http://localhost:8000` sans proxy). Lectures publiques ; écritures avec
`Authorization: Bearer <token>` d'un admin. Swagger sur `/api/docs` si `API_DOCS_ENABLED=true`.

| Méthode et chemin | Accès | Rôle |
| --- | --- | --- |
| `POST /auth/signup` `{username, email, password}` | public | Crée un compte `user`, renvoie `{user, destination, token}` |
| `POST /auth/login` `{email ou username, password}` | public | Token JWT (60 min) ; 10 échecs par compte et adresse = verrou 15 min |
| `POST /auth/logout` | connecté | Révoque le token |
| `GET /auth/me` | connecté | Profil |
| `GET /routes/`, `GET /routes/{id}` | public | Liste / détail |
| `POST /routes/` `{id, name, length_km?, lanes?, description?, priority?}` | admin | Création |
| `PUT /routes/{id}`, `DELETE /routes/{id}` | admin | Modification ; la suppression efface caméras, mesures, prédictions et arêtes de la route |
| `GET /cameras/`, `GET /cameras/{code}` | public | Caractéristiques + dernière mesure live |
| `POST /cameras/` `{camera_code, name, route_id, source_type, source_url, is_active, location_lat?, location_lon?}` | admin | `source_type` ∈ `local`, `rtsp`, `http`, `https` |
| `PUT /cameras/{code}`, `DELETE /cameras/{code}` | admin | Modification / suppression avec historique |
| `POST /cameras/{code}/start-live`, `.../stop-live` | admin | Active / désactive (le worker suit sous 5 s) |
| `GET /cameras/{code}/annotated-stream`, `.../raw-stream` | public | Flux MJPEG (balise `<img>`) |
| `GET /cameras/{code}/latest-jpeg`, `.../latest-frame` | public | Dernière image / dernière mesure JSON |
| `GET /stream/{code}` | public | Vidéo source MP4 (Range supporté) |
| `GET /map/nodes`, `GET /map/edges` | public | Graphe routier |
| `GET /map/nearest?lat=&lon=&exclude_id=` | public | Nœud le plus proche |
| `POST /map/path` `{start_node_id, end_node_id, use_congestion}` | public | Itinéraire : points, longueur, coût |
| `POST /chat/ask` `{message, user_lat?, user_lon?}` | public | Réponse de l'assistant ; message ≤ 500 caractères |
| `GET /users/?include_admin=false` | admin | Liste des comptes |
| `GET /health` | public | `{"status":"ok"}` |

```bash
TOKEN=$(curl -sk https://localhost/api/auth/login -H 'Content-Type: application/json' \
  -d '{"email":"admin@example.com","password":"MotDePasseAdmin1"}' | python3 -c 'import json,sys; print(json.load(sys.stdin)["token"]["access_token"])')
curl -sk https://localhost/api/routes/ -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d '{"id":"R1","name":"Avenue Habib Bourguiba","lanes":3}'
curl -sk https://localhost/api/cameras/ -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d '{"camera_code":"cam1","name":"Bourguiba","route_id":"R1","source_type":"local","source_url":"cam1_day.mp4","is_active":true,"location_lat":36.80,"location_lon":10.18}'
curl -sk https://localhost/api/cameras/cam1 | python3 -m json.tool
curl -sk https://localhost/api/chat/ask -H 'Content-Type: application/json' -d '{"message":"trafic sur la route R1 maintenant"}'
```

Codes d'erreur : 401 (token absent, expiré ou révoqué), 403 (non admin), 404, 400 (route inexistante, doublon,
données invalides), 413 (corps > 1 Mo), 422 (validation : `detail` liste les champs), 429 (`Retry-After`).

## 6. Configuration et tests

| Variable | Défaut | Rôle |
| --- | --- | --- |
| `POSTGRES_USER` / `POSTGRES_PASSWORD` / `POSTGRES_DB` | postgres / haya / traffic_db | Base de données |
| `JWT_SECRET_KEY` / `JWT_EXPIRE_MINUTES` | aléatoire / 60 | Signature et durée des sessions |
| `ADMIN_USERNAME` / `ADMIN_EMAIL` / `ADMIN_PASSWORD` | (vide) | Compte admin créé au démarrage |
| `SITE_ADDRESS` / `CADDY_TLS` / `COOKIE_SECURE` | localhost / (vide) / true | Adresse publique ; `tls internal` pour un nom privé ; `false` seulement en http |
| `YOLO_MODEL_PATH` | yolov8s.pt | Modèle YOLO (`yolov8n.pt` plus léger) |
| `METRICS_RETENTION_DAYS` | 0 (30 dans `.env.example`) | Supprime mesures et détections plus anciennes que N jours |
| `CONGESTION_WINDOW_MINUTES` | 15 | Âge maximal d'une mesure pour l'itinéraire |
| `GRAPH_CACHE_TTL_SEC` | 60 | Durée de vie du graphe en mémoire |
| `LOGIN_MAX_FAILURES` / `LOGIN_FAILURE_WINDOW_SECONDS` / `AUTH_IP_LIMIT_PER_MINUTE` | 10 / 900 / 120 | Protection force brute |
| `MAX_REQUEST_BODY_BYTES` | 1048576 | Taille maximale d'une requête |
| `API_DOCS_ENABLED` | false | Swagger sur `/api/docs` |
| `LOG_LEVEL` | INFO | Verbosité (aucun secret n'est journalisé) |

Tests : 107 tests dans `tests/`. Les tests backend **vident la base** visée : `ALLOW_DESTRUCTIVE_TESTS=1` obligatoire,
sur une base jetable :

```bash
docker run -d --name test-db -p 5433:5432 -e POSTGRES_PASSWORD=test -e POSTGRES_DB=traffic_test timescale/timescaledb:2.11.2-pg14
docker run -d --name test-redis -p 6380:6379 redis:7
pip install -r backend/requirements_api.txt pytest httpx
ALLOW_DESTRUCTIVE_TESTS=1 DATABASE_URL=postgresql://postgres:test@localhost:5433/traffic_test REDIS_URL=redis://localhost:6380/0 pytest
```

Tests navigateur (`tests/e2e`) et callbacks (`tests/frontend`) : définir `FRONTEND_URL`, `BACKEND_URL`,
`ADMIN_EMAIL`, `ADMIN_PASSWORD` (Playwright : `pip install playwright && playwright install chromium`).
CI : `.github/workflows/ci.yml`. Lint : `python -m pyflakes backend tests frontend/callbacks.py frontend/layouts.py`.

## 7. Dépannage et limites connues

| Symptôme | Cause probable | Que faire |
| --- | --- | --- |
| Ports 80/443 occupés | Autre serveur web | Changer les ports du service `proxy` (ex. `8443:443`) |
| Certificat refusé | Auto-signé pour `localhost` | Accepter l'exception ; domaine public en production |
| `Cannot reach the server` | Backend pas prêt / arrêté | `docker compose ps`, `docker compose logs backend` |
| `Invalid credentials` admin | `.env` changé après création, ou e-mail/nom déjà pris par un `user` | `docker compose logs backend \| grep -i admin` |
| `Too many attempts` | 10 échecs sur ce compte depuis cette adresse | Attendre 15 min ou `docker compose exec redis redis-cli flushdb` (dev) |
| Tuile grise, `N/A` | Modèle en téléchargement, caméra inactive, source introuvable | `docker compose logs -f worker` ; vidéo dans `backend/static/videos/` |
| Worker très lent | YOLO sur CPU | `YOLO_MODEL_PATH=yolov8n.pt`, moins de caméras, ou GPU |
| `No path found` | Graphe vide ou non connexe | Scripts de la section 4 ; `GET /api/map/edges` |
| Adresse introuvable | Nominatim indisponible / hors ligne | Réessayer ; héberger son propre géocodeur pour un usage intensif |
| Chatbot « pas assez de données » | Aucune mesure récente ni prédiction | Activer une caméra ; prédictions après 10 mesures sur 30 min |
| Build worker impossible sur Apple Silicon | Ancien `Dockerfile.worker` | Le dépôt actuel installe `torch==2.9.1` sans `+cpu` |
| Volume `yolo_models` d'une ancienne image | Droits root | `docker compose down && docker volume rm <projet>_yolo_models` |

Limites : TimescaleDB 2.11 / PostgreSQL 14 ; pas de supervision intégrée ; sauvegardes manuelles ; `avg_speed`
non calculée ; prédictions = régression linéaire sur 30 minutes.

## 8. Adapter le projet à un projet universitaire

| Objectif | Fichiers |
| --- | --- |
| Changer le détecteur (modèle, classes, piétons) | `backend/analysis/yolo_detector.py` (`VEHICLE_CLASSES`, `conf`, `imgsz`) |
| Formule de congestion, vitesse | `backend/analysis/metrics_builder.py` ; `backend/workers/camera_worker.py` (`ROAD_ROIS`, `SMOOTH_WINDOW`) |
| Meilleures prédictions (ARIMA, Prophet, réseau de neurones) | `backend/workers/prediction_worker.py` (`linear_forecast`, `build_predictions_for_route`) |
| Algorithme d'itinéraire / pondération | `backend/api/map.py` (`_a_star_path`, `_route_congestion_factors`) ; `backend/services/graph_cache.py` |
| Chatbot (intentions, LLM) | `backend/api/chatbot.py` (`ask_chat`, fonctions `_find_*`) |
| Nouvel endpoint | routeur dans `backend/api/`, schéma dans `backend/schemas/`, inclusion dans `backend/main.py`, test dans `tests/` ; `require_admin` / `get_current_user` (`backend/api/deps.py`) |
| Nouvelle table | `backend/models.py` (créée par `backend/init_db.py`) |
| Interface | `frontend/layouts.py`, `frontend/callbacks.py` (`api_url()`, `auth_headers()`), `frontend/assets/*.css` |
| Autre ville | `DEFAULT_MAP_CENTER` (`frontend/callbacks.py`) et `center` de `dl.Map` (`frontend/layouts.py`) |

Idées de sujets : comparer des modèles de prédiction sur les mesures accumulées ; estimer la vitesse par suivi des
véhicules (`avg_speed` existe) ; détecter des incidents (`traffic_incidents` prévue, non alimentée) ; importer le
réseau OSM d'une ville et évaluer les itinéraires ; remplacer le chatbot à règles par un modèle de langage qui
appelle l'API ; notifications (e-mail, Telegram) sur congestion `critical`.

Développement : après une modification, `docker compose build <service> && docker compose up -d <service>` (le
code est copié dans les images) ; pour itérer vite sur le backend, `uvicorn --reload` hors Docker.
Inspection : `backend/scripts/check_redis.py`, `docker compose exec timescaledb psql -U postgres traffic_db`.

Crédits et licence : projet développé par Zeineb Labidi et son binôme (dépôt `labidizeineb/SMART_TRAFFIC_SYSTEM`).
Le dépôt ne précise pas encore de licence : demandez l'accord de l'autrice avant toute réutilisation publique et
citez le dépôt. Les modèles YOLOv8 sont sous licence AGPL-3.0 (Ultralytics) ; les tuiles et le géocodage
OpenStreetMap suivent la politique d'utilisation d'OSM.
