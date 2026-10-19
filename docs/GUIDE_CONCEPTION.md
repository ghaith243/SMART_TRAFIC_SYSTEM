# Smart Traffic System – Guide de conception pour le refaire

Dernière mise à jour : 19 octobre 2026.

Ce guide décrit comment construire soi-même une plateforme de supervision du trafic routier (caméras analysées
par un détecteur d'objets, mesures en série temporelle, itinéraires tenant compte des bouchons, assistant
conversationnel, interfaces admin et usager). Il donne les choix de conception, les formules et les étapes ; le
code reste à écrire.

## 1. Objectif et périmètre fonctionnel

Le système observe des axes routiers (des « routes ») à travers des caméras, en déduit un niveau de congestion en
continu, et s'en sert pour guider les usagers. Deux publics : un administrateur qui déclare les routes et les
caméras, et des usagers qui consultent une carte et un assistant.

| Fonction | Version minimale (6 à 8 semaines) | Version complète |
| --- | --- | --- |
| Sources vidéo | Fichiers MP4 lus en boucle | + flux RTSP/HTTP de vraies caméras |
| Détection | YOLOv8 pré-entraîné (car, truck, bus, motorcycle), CPU | + zone de route par caméra, lissage, suivi pour la vitesse |
| Mesures | 1 ligne/s/caméra : véhicules, occupation, niveau (`low`/`medium`/`high`/`critical`) | + détections individuelles en saturation, rétention automatique |
| Admin | CRUD routes et caméras, flux annoté en direct, liste des utilisateurs | + activation à chaud, recherche, pagination |
| Usager | Carte avec les caméras et leur niveau, clic = flux | + recherche d'adresse, itinéraires « plus court » et « moins congestionné », historique |
| Itinéraire | A* sur un petit graphe construit depuis les caméras | + import OpenStreetMap, cache du graphe |
| Prédiction | — | Niveau à 5, 10 et 15 min par régression linéaire sur 30 min |
| Assistant | — | Questions en français sur une route, une caméra ou un trajet |
| Sécurité | Comptes admin/usager, mots de passe hachés, écritures réservées à l'admin | + cookie HttpOnly, limitation des tentatives, révocation, HTTPS |

Règles métier à fixer dès le départ : une caméra appartient à 0 ou 1 route ; une mesure appartient à une route et
à une caméra ; la congestion d'une route = la dernière mesure récente de ses caméras (la plus sévère) ; une mesure
de plus de 15 minutes ne compte plus comme « actuelle » ; l'inscription publique ne crée que des usagers,
l'administrateur est créé par configuration.

## 2. Architecture et choix techniques

Sept composants indépendants, chacun dans son conteneur, reliés par une base de données et un cache.

```
Navigateur ──https──▶ Proxy Caddy ──/──▶ Frontend Dash ──appels internes──▶ Backend FastAPI
                           └─/api────────────────────────────────────────▶ Backend FastAPI
Backend ──SQL──▶ TimescaleDB        Backend ──cache, tokens──▶ Redis
Worker YOLO ──mesures 1/s──▶ TimescaleDB    Worker YOLO ──images annotées──▶ Redis
Prédicteur ──prédictions──▶ TimescaleDB
```

| Composant | Choix retenu | Pourquoi | Alternatives |
| --- | --- | --- | --- |
| API | Python 3.12 + FastAPI + Pydantic 2 + SQLAlchemy 2 | Validation automatique, OpenAPI gratuite, même langage que la vision | Flask + Marshmallow, Django REST |
| Base | PostgreSQL + extension TimescaleDB | Des millions de mesures ; découpage par date et rétention automatique | PostgreSQL seul avec index sur la date |
| Cache | Redis | Dernière image/mesure par caméra avec expiration 120 s, compteurs de connexion, sessions révoquées | Dictionnaire en mémoire (déconseillé) |
| Worker vidéo | OpenCV + Ultralytics YOLOv8, PyTorch CPU | Modèle COCO pré-entraîné ; `yolov8n` fait 5-10 images/s sur un portable | YOLOv5, ONNX, GPU |
| Prédicteur | Script Python périodique | Ne pas ralentir la vidéo | Tâche planifiée dans l'API |
| Frontend | Dash + dash-leaflet, gunicorn | Tout en Python, carte intégrée, pas de build JS | React/Vue + Leaflet |
| Proxy | Caddy | HTTPS automatique, un seul port exposé | nginx + certbot, Traefik |

Principes : le navigateur ne parle qu'au proxy (une origine, pas de CORS) ; le frontend appelle l'API côté
serveur et garde la session dans un cookie HttpOnly ; seuls l'API, le worker et le prédicteur accèdent à la base ;
aucun composant ne garde d'état important en mémoire.

## 3. Modèle de données

Identifiants des routes et caméras en texte choisi par l'admin (ex. `R1`, `cam1`). Horodatages en UTC.

| Table | Colonnes | Remarques |
| --- | --- | --- |
| `users` | id, username (unique), email (unique, minuscules), hashed_password, role, is_active, created_at, updated_at | PBKDF2-HMAC-SHA256, 600 000 itérations, sel par utilisateur |
| `routes` | id (texte), name, length_km, lanes, description, priority, created_at | Identifiant : lettres, chiffres, espace, `.`, `-` (jamais `/`) |
| `cameras` | id, camera_code (unique), route_id, name, source_type (`local`/`rtsp`/`http`/`https`), source_url, location_lat, location_lon, is_active, created_at | Index sur route_id |
| `traffic_metrics` | route_id, timestamp (clé composée), camera_id, vehicle_count, avg_speed, congestion_level, congestion_score, processing_time, created_at | Hypertable sur timestamp ; index camera_id ; 86 400 lignes/caméra/jour |
| `vehicle_detections` | id, route_id, metric_timestamp, vehicle_type, confidence, bbox_x1..y2, track_id, created_at | Index (route_id, metric_timestamp) ; **pas de clé étrangère vers l'hypertable** |
| `traffic_predictions` | id, route_id, prediction_time, target_timestamp, horizon_minutes, predicted_vehicle_count, predicted_congestion_level, model_name | Index (route_id, horizon_minutes, prediction_time) |
| `traffic_incidents` | id, route_id, incident_type, severity, message, detected_at, started_at, ended_at, source | Extension (alertes) |
| `road_nodes` | id, code (unique), name, latitude, longitude | Index (latitude, longitude) |
| `road_edges` | id, from_node_id, to_node_id, route_id (nullable), length_m, base_travel_time_sec, is_bidirectional | Index sur les trois clés |

Cascades explicites (une transaction) : supprimer une route efface caméras, mesures, détections, prédictions,
incidents, arêtes ; supprimer une caméra efface ses mesures et détections. Les nœuds sont partagés et conservés.
Schéma créé par un script `init_db` idempotent au démarrage (tables, extension, `create_hypertable`, index,
rétention optionnelle, compte admin).

## 4. Pipeline vidéo (worker)

1. Toutes les 5 s, relire `cameras` : ouvrir les nouvelles actives (`cv2.VideoCapture`, FFmpeg, buffer 1), fermer les autres. Source locale = nom de fichier dans le dossier des vidéos (refuser chemins absolus et `..`) ; vidéo finie = retour au début ; source qui ne s'ouvre pas = réessai après 10 s.
2. Lire une image et la passer telle quelle (BGR) à YOLOv8 : `conf=0.35, iou=0.5, imgsz=640, classes=[car, truck, bus, motorcycle]` ; ignorer les boîtes < 250 px².
3. Zone route : masque polygonal par caméra (défaut : trapèze sur 90 % de la hauteur) ; garder les boîtes à ≥ 5 % dans la zone. Occupation = surface des boîtes ∩ zone / surface de la zone.
4. Lissage : moyenne glissante sur 10 images du nombre de véhicules et de l'occupation.
5. Score = 0,55 × min(véhicules/30, 1) + 0,45 × min(occupation/0,22, 1) ; `low` < 0,25 ≤ `medium` < 0,50 ≤ `high` < 0,75 ≤ `critical`. Étalonner 30 et 0,22 sur vos vidéos.
6. Redis (expiration 120 s) : `camera:frame:<code>` (JSON) et `camera:jpeg:<code>` (JPEG qualité 80).
7. Au plus 1 insertion/s dans `traffic_metrics` ; détections individuelles (30 max) seulement en `high`/`critical`.
8. Si le traitement dépasse 1/fps, sauter les images en retard (`cap.grab()`).

Robustesse : caméra supprimée pendant le flux → l'oublier ; base inaccessible → garder la liste et réessayer ;
boucle dans le processus principal pour qu'un plantage arrête le conteneur. Annotation : rectangles verts +
`type confiance` ; flux MJPEG `multipart/x-mixed-replace` (une image toutes les 50 ms) dans une balise `<img>`.

## 5. API REST et sécurité

| Endpoint | Accès | Comportement |
| --- | --- | --- |
| `POST /auth/signup` | public | Rôle forcé à `user`, e-mail en minuscules, mot de passe 8 à 1024 caractères |
| `POST /auth/login` | public | JWT HS256 60 min avec `jti` ; même message pour compte inconnu et mauvais mot de passe |
| `POST /auth/logout` | connecté | `jti` inscrit dans Redis jusqu'à expiration |
| `GET /auth/me` | connecté | Profil |
| `/routes/`, `/routes/{id}` | lecture publique, écriture admin | CRUD, suppression en cascade |
| `/cameras/`, `/cameras/{code}` | idem | Fiche + dernière mesure Redis (`N/A` sinon) |
| `POST /cameras/{code}/start-live`, `stop-live` | admin | Bascule `is_active` |
| `GET /cameras/{code}/annotated-stream`, `raw-stream`, `latest-jpeg`, `latest-frame` | public | Depuis Redis ; image grise si rien |
| `GET /stream/{code}` | public | Vidéo source, `Range`, confinée au dossier |
| `GET /map/nodes`, `/map/edges`, `/map/nearest?lat&lon&exclude_id` | public | Graphe ; plus proche par boîte croissante (1,5 km → 12 km) |
| `POST /map/path` | public | A* ; `use_congestion` |
| `POST /chat/ask` | public | Assistant ; message ≤ 500 caractères |
| `GET /users/` | admin | Sans les hachages ; admins exclus sauf `include_admin=true` |
| `GET /health` | public | Healthchecks |

Authentification : `get_current_user` lit `Authorization: Bearer`, vérifie signature/expiration, rejette un `jti`
révoqué, puis **relit le rôle en base** ; `require_admin` par-dessus. Secret JWT par configuration (aléatoire +
avertissement sinon).

Force brute : compteur Redis par (compte, adresse client), INCR atomique + EXPIRE, remis à zéro au succès,
blocage 15 min au-delà de 10 ; plafond 120/min par adresse sur `/auth/*` ; adresse réelle via `X-Forwarded-For`
uniquement depuis des proxys de confiance.

Validation et limites : longueurs maximales (nom 200, description 2000, URL 2048), bornes lat/lon, motif pour les
identifiants, `source_type` fermé ; corps > 1 Mo → 413 avant analyse ; octet NUL → 400 ; en-têtes `nosniff`,
`X-Frame-Options: DENY`, `Referrer-Policy`, `Cache-Control: no-store` sur `/auth` et `/users` ; Swagger désactivé par
défaut ; journaux sans mot de passe, token ni URL de connexion.

## 6. Itinéraire et graphe routier

Construire le graphe :

1. Depuis les caméras : un nœud par caméra géolocalisée ; sur une route, relier les caméras dans l'ordre géographique ; relier chaque caméra à la plus proche d'une autre route si < 1 200 m. Longueur = haversine ; temps de base = longueur / 13,9 m/s.
2. Grille synthétique : nœuds tous les 250 m, arêtes droite/bas, route = caméra la plus proche du milieu.
3. Import OpenStreetMap : parser un `.osm` (`iterparse`), garder les `way` avec `highway` ∈ {motorway, trunk, primary, secondary, tertiary, unclassified, residential, service, living_street + liens}, une arête par paire de nœuds consécutifs, `is_bidirectional = false` si `oneway=yes` (inverser si `-1`), puis attribuer les routes.

Facteur de congestion d'une route = `1 + score × 3` (dernière mesure de moins de 15 min ; `max(timestamp)` par
route puis jointure) ; sans mesure récente, 1. A* : tas sur `coût + heuristique` (haversine, admissible), ensemble
fermé pour ignorer les entrées périmées, reconstruction par `came_from` ; renvoyer points, longueur réelle et coût.
Performance : charger nœuds/arêtes par colonnes et garder le graphe 60 s en mémoire (180 ms → 13 ms sur 10 000
nœuds) ; invalider à la suppression d'une route ; recharger si un nœud demandé est inconnu. `nearest` : boîte de
1,5 km élargie par pas de 1,5 km jusqu'à 12 km, tri par `(Δlat² + Δlon²)`, exclusion du nœud de départ pour l'arrivée.

## 7. Prédictions et assistant conversationnel

Prédicteur (toutes les 60 s) : pour chaque route ayant ≥ 10 mesures sur 30 min, régression linéaire `y = a + b·t`
sur le nombre de véhicules et le score, extrapolation à +5, +10, +15 min, score borné à [0, 1], niveau par les
mêmes seuils ; supprimer les prédictions futures de la route avant d'insérer ; une prédiction de plus de 30 min est
périmée. Brique à remplacer pour un sujet de recherche (ARIMA, Prophet, LSTM). Le même script purge les détections
au-delà de la rétention.

Assistant à règles :

1. Normaliser : minuscules, accents retirés (NFKD → ASCII), ponctuation → espaces.
2. Indices : horizon (`dans 15 min`), trajet (`de`, `aller`, `trajet`, `chemin`, `vers`), trafic (`trafic`, `bouchon`, `embouteillage`, `congestion`, `circulation`), rue/avenue, route, caméra.
3. Entités par sous-chaînes : nœuds (code ou nom ≥ 3 caractères ; codes de 1-2 caractères sur frontière de mot), routes (id, nom, description), caméras (jetons ≥ 3 caractères, jamais une lettre isolée). Trajet : `de X a/vers Y`.
4. Branche, dans l'ordre : trajet entre deux nœuds (A* ; niveau = prédiction si horizon, sinon dernière mesure, sinon ratio coût/longueur) ; trajet entre deux routes (paire de nœuds distincts la plus proche + niveau des caméras) ; destination sans départ → demander le départ ; état d'une route (prédiction, sinon caméra la plus chargée, sinon dernière mesure) ; état d'une caméra ; sinon aide avec exemples.
5. Réponse JSON : texte, intention, niveau, `is_congested`, routes, tracé, caméra, suggestions. Position GPS de l'usager = départ implicite.

## 8. Interfaces web

Une application Dash avec routage par URL ; conteneurs admin / usager / connexion / inscription affichés selon le
chemin et la session.

| Page | Contenu | Conception |
| --- | --- | --- |
| `/login`, `/admin/login`, `/signup` | Formulaires | Le callback appelle l'API côté serveur puis pose le JWT dans un cookie `HttpOnly; Secure; SameSite=Lax` |
| `/admin/routes` | Tableau paginé (5), recherche, fenêtres ajout/modification/suppression avec confirmation | Chaque action lit le cookie, appelle l'API avec `Bearer`, affiche l'erreur renvoyée |
| `/admin/cameras` | Tuiles (6) : direct `<img src=…/annotated-stream>`, véhicules, niveau, actif, modifier/supprimer, tuile « + » | Tuiles rendues uniquement sur cette page (flux infinis, 6 connexions par hôte) |
| `/admin/users` | Tableau, recherche | Lecture seule |
| `/user` | Carte plein écran, marqueurs caméras (clic = flux), recherche d'adresse (Nominatim côté serveur, cache), itinéraire (départ, arrivée, inversion, « ma position »), historique, assistant | Rafraîchir toutes les 10 s sans recentrer ; deux tracés ; recalculer après inversion |

Garde de session côté serveur sur chaque callback admin (expiration et rôle du cookie ; l'API fait foi) ;
minuteur de 30 s qui déconnecte à l'expiration ; déconnexion = `POST /auth/logout` + cookie effacé ; messages
sans exception ni URL interne ; identifiants encodés dans les URL. Production : gunicorn (2 × 4), limite 1 Mo,
callbacks inconnus → 400 silencieux, SRI sur la CSS Leaflet.

## 9. Déploiement

| Service | Image / commande | Détails |
| --- | --- | --- |
| timescaledb | `timescale/timescaledb:<version>-pg14` | Volume ; healthcheck `pg_isready` |
| redis | `redis:7`, sans persistance, `maxmemory 256mb allkeys-lru` | Contenu reconstructible |
| backend | `init_db && uvicorn main:app --root-path /api --no-server-header` | Dépend de la base et de Redis ; healthcheck `/health` |
| worker | `python -m camera_worker` | `libgl1`, `libglib2.0`, PyTorch CPU (`torch==2.9.1` sans `+cpu`, compatible ARM) ; volume pour les poids |
| predictor | `python -m prediction_worker --interval-sec 60` | Même image que le backend |
| frontend | `gunicorn -b 0.0.0.0:8050 -w 2 --threads 4 app:server` | `API_INTERNAL_URL=http://backend:8000`, `API_PUBLIC_URL=/api` |
| proxy | `caddy:2`, Caddyfile de 15 lignes | `/api/*` → backend (`flush_interval -1`), reste → frontend ; HSTS ; sans en-tête `Server` |

Toutes les images : `python:3.12-slim`, code copié, utilisateur non-root. Configuration par `.env` (jamais commité) :
identifiants PostgreSQL (URL construite avec encodage), `JWT_SECRET_KEY`, `JWT_EXPIRE_MINUTES`, `ADMIN_*`,
`SITE_ADDRESS` (`localhost` = certificat local ; domaine = Let's Encrypt), `COOKIE_SECURE`,
`METRICS_RETENTION_DAYS`, `YOLO_MODEL_PATH`, `LOG_LEVEL`, seuils de limitation, fenêtre de congestion, durée du
cache. Exploitation : `docker compose logs -f`, `docker compose ps`, sauvegarde `pg_dump -Fc` planifiée, contrôles
après déploiement (`/api/health`, connexion admin, lignes `OK` du worker).

## 10. Plan de réalisation, structure et tests

1. Base et API de gestion : schéma, `init_db`, CRUD, authentification, tests API (1 semaine).
2. Worker vidéo : MP4, YOLO, score, mesure, image annotée, endpoint de flux (1 à 2 semaines).
3. Interface admin (1 semaine).
4. Carte usager : caméras, flux, recherche d'adresse (1 semaine).
5. Graphe et itinéraire : construction, A*, deux tracés (1 semaine).
6. Prédictions et assistant (1 semaine).
7. Durcissement : cookie, limitation, validation, en-têtes, tests de sécurité (1 semaine).
8. Déploiement Compose + proxy TLS, documentation, soutenance.

```
projet/
  backend/
    api/          routes.py cameras.py auth.py map.py chatbot.py users.py video_stream.py deps.py
    analysis/     yolo_detector.py metrics_builder.py
    services/     redis_camera_service.py graph_cache.py
    utils/        security.py rate_limit.py text.py clock.py
    workers/      camera_worker.py prediction_worker.py sources.py
    scripts/      build_edges_from_cameras.py import_osm_roads.py generate_road_grid.py
    config/settings.py  models.py  schemas/  init_db.py  main.py  middleware.py
    static/videos/      Dockerfile  Dockerfile.worker  requirements_api.txt  requirements_worker.txt
  frontend/       app.py layouts.py callbacks.py config.py assets/  Dockerfile  requirements_fe.txt
  proxy/Caddyfile   docker-compose.yml   .env.example   tests/   scripts/backup_db.sh
```

Tests à écrire : API (anonyme/usager/admin sur chaque endpoint, rôle forcé à l'inscription, e-mail insensible à la
casse, tokens expirés/forgés, verrouillage, 422 hors bornes, cascades, insertion sur l'hypertable) ; unitaires
(seuils, régression, normalisation, A* avec sens uniques, sources vidéo hors dossier refusées) ; itinéraire sur un
graphe carré à 4 nœuds (détour préféré quand la route courte est saturée, plus quand la mesure a > 15 min) ;
assistant (une question par branche) ; navigateur (Playwright : connexion, parcours admin et usager, navigation
déconnectée, zéro erreur console). Intégration continue avec un PostgreSQL/TimescaleDB et un Redis de service.

## 11. Pièges rencontrés

| Piège | Effet | Parade |
| --- | --- | --- |
| Clé étrangère de `vehicle_detections` vers l'hypertable | TimescaleDB la refuse : **toutes** les insertions du worker échouent dès que la congestion est élevée | Pas de FK vers l'hypertable ; nettoyage explicite |
| Convertir l'image en RGB avant YOLO (Ultralytics) | Couleurs inversées, détection dégradée | Passer l'image BGR d'OpenCV telle quelle |
| `datetime.utcnow()` naïf + `.timestamp()` pour l'expiration du JWT | Hors UTC, un token de 60 min expire immédiatement (décalage = fuseau) | Horodatages conscients du fuseau (`datetime.now(timezone.utc)`) |
| SQLAlchemy ≥ 2.1 et `postgresql://` | Cherche le pilote psycopg 3 | Forcer `postgresql+psycopg2://` ou installer psycopg 3 |
| Roues PyTorch `+cpu` | N'existent pas pour ARM (Apple Silicon) | Épingler `torch==2.9.1` sans suffixe depuis l'index CPU |
| Flux MJPEG dans des tuiles rendues sur toutes les pages | Jusqu'à 6 connexions permanentes par onglet, autres requêtes bloquées | Rendre les tuiles seulement sur la page caméras |
| Caméra supprimée pendant qu'elle est traitée | Erreurs de FK en boucle jusqu'au rafraîchissement | Oublier la caméra dès la première erreur |
| Limitation de débit par adresse IP derrière un frontend | Tous les usagers partagent l'adresse du serveur Dash : un seul client bloque tout le monde | Transmettre l'adresse réelle (`X-Forwarded-For` depuis des proxys de confiance) et limiter par (compte, adresse) |
| Token JWT dans `localStorage` | Lisible par tout script injecté | Cookie HttpOnly posé par le serveur |
| Serveur de développement Dash (`debug=True`, `0.0.0.0`) en production | Débogueur exposé | gunicorn, debug par variable d'environnement |
| Identifiant de route contenant `/` | Impossible à modifier ou supprimer via `/routes/{id}` | Motif d'identifiant strict |
| Chatbot qui apparie une caméra sur une lettre (« r ») | Faux positifs permanents | Jetons de 3 caractères minimum |
| Graphe rechargé en objets ORM à chaque requête | 180 ms par itinéraire sur 10 000 nœuds | Requêtes par colonnes + cache mémoire |
| Octet NUL dans une URL ou un champ | PostgreSQL lève une erreur → 500 | Rejeter en 400 avant la base |
| Tests qui vident la base par défaut | Risque d'effacer une vraie base | Opt-in explicite (`ALLOW_DESTRUCTIVE_TESTS=1`) et base jetable |

## 12. Ressources utiles

- Ultralytics YOLOv8 (documentation, modèles pré-entraînés, licence AGPL-3.0) : https://docs.ultralytics.com
- TimescaleDB (hypertables, `create_hypertable`, politiques de rétention) : https://docs.timescale.com
- FastAPI (dépendances, sécurité, `TestClient`) : https://fastapi.tiangolo.com
- Dash et dash-leaflet : https://dash.plotly.com, https://www.dash-leaflet.com
- OpenStreetMap : export d'une zone (https://www.openstreetmap.org/export), format `.osm`, politique d'usage des tuiles et de Nominatim (https://operations.osmfoundation.org/policies/)
- Caddy (HTTPS automatique, `reverse_proxy`) : https://caddyserver.com/docs
- OWASP ASVS pour la liste des contrôles de sécurité : https://owasp.org/www-project-application-security-verification-standard/
- Vidéos de trafic libres pour les tests : chercher « traffic camera dataset » (par ex. UA-DETRAC, Pexels) en vérifiant la licence.
