import math
import re
import time
import requests
from urllib.parse import quote

import dash
from dash import clientside_callback
import dash_leaflet as dl
from dash import callback, ctx, dcc, html
from dash.dependencies import Input, Output, State, ALL

from config import (
    API_AUTH_URL,
    API_INTERNAL_URL,
    API_PUBLIC_URL,
    PAGE_SIZE,
)


# SIDEBARS / NAV
@callback(
    Output("side-nav", "className"),
    Output("sidebar-toggle-icon", "src"),
    Output("app-shell", "className"),
    Input("sidebar-toggle", "n_clicks"),
)
def toggle_sidebar(n_clicks):
    if not n_clicks or n_clicks % 2 == 0:
        sidebar_class = "side-nav active"
        icon_src = "/assets/icons/Close.svg"
        shell_class = "app-shell sidebar-open"
    else:
        sidebar_class = "side-nav"
        icon_src = "/assets/icons/Menu.svg"
        shell_class = "app-shell"
    return sidebar_class, icon_src, shell_class


@callback(
    Output("page-routes", "style"),
    Output("page-cameras", "style"),
    Output("page-users", "style"),
    Input("url", "pathname"),
)
def switch_admin_pages(pathname):
    show = {"display": "block"}
    hide = {"display": "none"}
    if pathname == "/admin/cameras":
        return hide, show, hide
    if pathname == "/admin/users":
        return hide, hide, show
    return show, hide, hide


@callback(
    Output("nav-routes", "className"),
    Output("nav-cameras", "className"),
    Output("nav-users", "className"),
    Input("url", "pathname"),
)
def set_active_link(pathname):
    routes_active = pathname in ("/admin/routes", "/admin", "/admin/")
    cameras_active = pathname == "/admin/cameras"
    users_active = pathname == "/admin/users"
    return (
        "menu-link active" if routes_active else "menu-link",
        "menu-link active" if cameras_active else "menu-link",
        "menu-link active" if users_active else "menu-link",
    )


@callback(
    Output("user-profile-menu", "className"),
    Input("user-profile-btn", "n_clicks"),
    prevent_initial_call=True,
)
def toggle_user_profile_menu(n_clicks):
    if not n_clicks:
        return dash.no_update
    return "user-profile-menu open" if n_clicks % 2 == 1 else "user-profile-menu"


@callback(
    Output("admin-profile-menu", "className"),
    Input("admin-profile-btn", "n_clicks"),
    prevent_initial_call=True,
)
def toggle_admin_profile_menu(n_clicks):
    if not n_clicks:
        return dash.no_update
    return "top-navbar__profile-menu open" if n_clicks % 2 == 1 else "top-navbar__profile-menu"


clientside_callback(
    """
    function(pathname, containerStyle) {
        const isUser = (pathname || "").startsWith("/user");
        const display = containerStyle && containerStyle.display;
        if (isUser && display !== "none") {
            setTimeout(function() {
                window.dispatchEvent(new Event("resize"));
            }, 200);
        }
        return Date.now();
    }
    """,
    Output("user-map-resize-signal", "children"),
    Input("url", "pathname"),
    Input("user-container", "style"),
)


clientside_callback(
    """
    function(req) {
        return window.dash_clientside.gmaps.get_position(req);
    }
    """,
    Output("user-geo-store", "data"),
    Input("user-geo-request", "data"),
)


@callback(
    Output("signup-title", "children"),
    Input("url", "pathname"),
)
def set_signup_title(pathname):
    if (pathname or "").startswith("/admin"):
        return "Hello Admin, Ready to Get Started?"
    return "Hello, Ready to Get Started?"


@callback(
    Output("page-splash", "style"),
    Output("splash-timer", "disabled"),
    Output("splash-target", "data"),
    Input("url", "pathname"),
    State("auth-token", "data"),
    State("auth-role", "data"),
)
def toggle_splash(pathname, token, role):
    hide = {"display": "none"}
    show = {"display": "flex"}
    if token:
        return hide, True, ""
    if pathname == "/":
        return show, False, "/login"
    if pathname == "/admin":
        return show, False, "/admin/login"
    return hide, True, ""


@callback(
    Output("url", "pathname", allow_duplicate=True),
    Input("splash-timer", "n_intervals"),
    State("splash-timer", "disabled"),
    State("splash-target", "data"),
    prevent_initial_call=True,
)
def splash_redirect(n_intervals, disabled, target):
    if disabled or not target:
        return dash.no_update
    if not n_intervals:
        return dash.no_update
    return target


#   ROUTING 
@callback(
    Output("admin-container", "style"),
    Output("page-login", "style"),
    Output("page-signup", "style"),
    Output("user-container", "style"),
    Input("url", "pathname"),
    State("auth-token", "data"),
    State("auth-role", "data"),
)
def route_visibility(pathname, token, role):
    hide = {"display": "none"}
    show = {"display": "block"}

    if token:
        if role == "admin":
            return show, hide, hide, hide
        return hide, hide, hide, show

    if pathname in ("/", "/admin"):
        return hide, hide, hide, hide

    if pathname in ("/signup", "/admin/signup"):
        return hide, hide, show, hide

    return hide, show, hide, hide


#   AUTH
@callback(
    Output("auth-token", "data", allow_duplicate=True),
    Output("auth-username", "data", allow_duplicate=True),
    Output("auth-role", "data", allow_duplicate=True),
    Output("login-error", "children"),
    Output("url", "pathname", allow_duplicate=True),
    Input("login-submit", "n_clicks"),
    State("login-email", "value"),
    State("login-password", "value"),
    State("url", "pathname"),
    prevent_initial_call=True,
)
def handle_login(n_clicks, email, password, pathname):
    if not n_clicks:
        return dash.no_update, dash.no_update, dash.no_update, dash.no_update, dash.no_update

    if not email or not password:
        return dash.no_update, dash.no_update, dash.no_update, "Email and password are required.", dash.no_update

    try:
        resp = requests.post(
            f"{API_AUTH_URL}/auth/login",
            json={"email": email, "password": password},
            timeout=10,
        )

        if resp.status_code != 200:
            msg = (
                resp.json().get("detail")
                if resp.headers.get("content-type", "").startswith("application/json")
                else resp.text
            )
            return dash.no_update, dash.no_update, dash.no_update, msg, dash.no_update

        data = resp.json()
        token = data["token"]["access_token"]
        role = data["token"].get("role") or data["user"].get("role")

        if (pathname or "") == "/admin/login" and role != "admin":
            return dash.no_update, dash.no_update, dash.no_update, "This account is not an admin.", dash.no_update

        destination = "/admin/routes" if role == "admin" else "/user"
        return token, data["user"]["username"], role, "", destination

    except Exception as e:
        return dash.no_update, dash.no_update, dash.no_update, f"Login error: {e}", dash.no_update


@callback(
    Output("auth-token", "data", allow_duplicate=True),
    Output("auth-username", "data", allow_duplicate=True),
    Output("auth-role", "data", allow_duplicate=True),
    Output("signup-error", "children"),
    Output("url", "pathname", allow_duplicate=True),
    Input("signup-submit", "n_clicks"),
    State("signup-email", "value"),
    State("signup-username", "value"),
    State("signup-password", "value"),
    State("signup-confirm-password", "value"),
    State("url", "pathname"),
    prevent_initial_call=True,
)
def handle_signup(n_clicks, email, username, password, confirm_password, pathname):
    if not n_clicks:
        return dash.no_update, dash.no_update, dash.no_update, dash.no_update, dash.no_update

    if not email or not username or not password or not confirm_password:
        return dash.no_update, dash.no_update, dash.no_update, "All fields are required.", dash.no_update

    if not is_valid_email(email):
        return dash.no_update, dash.no_update, dash.no_update, "Invalid email format.", dash.no_update

    if password != confirm_password:
        return dash.no_update, dash.no_update, dash.no_update, "Passwords do not match.", dash.no_update

    try:
        inferred_role = "admin" if (pathname or "").startswith("/admin") else "user"

        resp = requests.post(
            f"{API_AUTH_URL}/auth/signup",
            json={
                "email": email,
                "username": username,
                "password": password,
                "role": inferred_role,
            },
            timeout=10,
        )

        if resp.status_code not in (200, 201):
            msg = (
                resp.json().get("detail")
                if resp.headers.get("content-type", "").startswith("application/json")
                else resp.text
            )
            return dash.no_update, dash.no_update, dash.no_update, msg, dash.no_update

        target_login = "/admin/login" if inferred_role == "admin" else "/login"
        return None, None, None, "", target_login

    except Exception as e:
        return dash.no_update, dash.no_update, dash.no_update, f"Signup error: {e}", dash.no_update


@callback(
    Output("auth-token", "data", allow_duplicate=True),
    Output("auth-username", "data", allow_duplicate=True),
    Output("auth-role", "data", allow_duplicate=True),
    Output("url", "pathname", allow_duplicate=True),
    Input("logout-btn-admin", "n_clicks"),
    Input("logout-btn-user", "n_clicks"),
    State("url", "pathname"),
    prevent_initial_call=True,
)
def handle_logout(n_clicks_admin, n_clicks_user, pathname):
    if not n_clicks_admin and not n_clicks_user:
        return dash.no_update, dash.no_update, dash.no_update, dash.no_update

    target = "/admin/login" if (pathname or "").startswith("/admin") else "/login"
    return None, None, None, target


@callback(
    Output("user-welcome", "children"),
    Input("auth-username", "data"),
)
def update_user_welcome(username):
    return ""


# USER MAP (Leaflet)
DEFAULT_MAP_CENTER = (36.8090, 10.1590)

CAMERA_SVG = (
    "<svg xmlns='http://www.w3.org/2000/svg' width='32' height='32' viewBox='0 0 32 32'>"
    "<rect x='4' y='10' width='18' height='12' rx='3' fill='#1D4ED8'/>"
    "<circle cx='13' cy='16' r='4.5' fill='#E0F2FE'/>"
    "<circle cx='13' cy='16' r='2.2' fill='#1D4ED8'/>"
    "<path d='M22 12L28 9V23L22 20V12Z' fill='#3B82F6'/>"
    "</svg>"
)
CAMERA_SVG_URI = f"data:image/svg+xml;utf8,{quote(CAMERA_SVG)}"


@callback(
    Output("user-map-layer", "children"),
    Output("cameras-cache", "data"),
    Output("user-map", "center"),
    Output("user-map", "zoom"),
    Input("user-map-interval", "n_intervals"),
    Input("user-path-store", "data"),
    Input("user-map-center", "data"),
    Input("user-map-zoom", "data"),
    Input("url", "pathname"),
    State("cameras-cache", "data"),
)
def update_user_map(n_intervals, path_data, center_store, zoom_store, pathname, cached_cameras):
    if not (pathname or "").startswith("/user"):
        return dash.no_update, dash.no_update, dash.no_update, dash.no_update

    cameras = []
    edges = []
    show_edges = False

    try:
        cameras_resp = requests.get(f"{API_INTERNAL_URL}/cameras/", timeout=3)
        cameras_resp.raise_for_status()
        cameras = cameras_resp.json() or []
    except Exception:
        cameras = cached_cameras or []
    if not cameras and cached_cameras:
        cameras = cached_cameras

    if show_edges:
        try:
            edges_resp = requests.get(f"{API_INTERNAL_URL}/map/edges", timeout=3)
            edges_resp.raise_for_status()
            edges = edges_resp.json() or []
        except Exception:
            edges = []

    edge_polylines = []
    edge_positions = []
    if show_edges:
        for e in edges:
            from_lat = safe_float(e.get("from_lat"))
            from_lon = safe_float(e.get("from_lon"))
            to_lat = safe_float(e.get("to_lat"))
            to_lon = safe_float(e.get("to_lon"))
            if from_lat is None or from_lon is None or to_lat is None or to_lon is None:
                continue
            positions = [[from_lat, from_lon], [to_lat, to_lon]]
            edge_positions.extend(positions)
            edge_polylines.append(
                dl.Polyline(
                    positions=positions,
                    color="#94a3b8",
                    weight=1,
                    opacity=0.08,
                )
            )

    cam_lats, cam_lons = [], []
    camera_markers = []
    camera_icon = {
        "iconUrl": "/assets/icons/camera-pin.svg",
        "iconSize": [34, 34],
        "iconAnchor": [17, 34],
        "className": "user-camera-icon",
    }

    for cam in cameras:
        lat = safe_float(cam.get("location_lat"))
        lon = safe_float(cam.get("location_lon"))
        if lat is None or lon is None:
            continue
        cam_lats.append(lat)
        cam_lons.append(lon)

        code = cam.get("camera_code") or ""
        camera_markers.append(
            dl.Marker(
                id={"type": "user-camera-marker", "index": code},
                position=[lat, lon],
                icon=camera_icon,
                children=dl.Tooltip(cam.get("name") or code),
            )
        )

    path_positions = []
    start_marker = None
    end_marker = None
    start_lat = None
    start_lon = None
    end_lat = None
    end_lon = None

    if path_data:
        start = path_data.get("start") or {}
        end = path_data.get("end") or {}
        start_lat = safe_float(start.get("lat"))
        start_lon = safe_float(start.get("lon"))
        end_lat = safe_float(end.get("lat"))
        end_lon = safe_float(end.get("lon"))

        raw_positions = path_data.get("path_positions") or []
        for p in raw_positions:
            if isinstance(p, (list, tuple)) and len(p) == 2:
                lat = safe_float(p[0])
                lon = safe_float(p[1])
            elif isinstance(p, dict):
                lat = safe_float(p.get("latitude") or p.get("lat"))
                lon = safe_float(p.get("longitude") or p.get("lon"))
            else:
                continue
            if lat is None or lon is None:
                continue
            path_positions.append([lat, lon])

        if not path_positions:
            path_points = path_data.get("path") or []
            for p in path_points:
                lat = safe_float(p.get("latitude") or p.get("lat"))
                lon = safe_float(p.get("longitude") or p.get("lon"))
                if lat is None or lon is None:
                    continue
                path_positions.append([lat, lon])
        if not path_positions:
            start_node_id = path_data.get("start_node_id")
            end_node_id = path_data.get("end_node_id")
            if start_node_id and end_node_id and start_node_id != end_node_id:
                try:
                    resp = requests.post(
                        f"{API_INTERNAL_URL}/map/path",
                        json={
                            "start_node_id": start_node_id,
                            "end_node_id": end_node_id,
                            "use_congestion": False,
                        },
                        timeout=5,
                    )
                    resp.raise_for_status()
                    path_payload = resp.json() or {}
                    for p in path_payload.get("path") or []:
                        lat = safe_float(p.get("latitude") or p.get("lat"))
                        lon = safe_float(p.get("longitude") or p.get("lon"))
                        if lat is None or lon is None:
                            continue
                        path_positions.append([lat, lon])
                except Exception:
                    path_positions = path_positions

    if path_positions:
        if start_lat is None or start_lon is None:
            start_lat, start_lon = path_positions[0]
        if end_lat is None or end_lon is None:
            end_lat, end_lon = path_positions[-1]


    zoom = float(zoom_store or 12)

    if isinstance(center_store, dict) and center_store.get("lat") is not None and center_store.get("lon") is not None:
        center_lat = float(center_store["lat"])
        center_lon = float(center_store["lon"])
    else:
        center_lat, center_lon = DEFAULT_MAP_CENTER
        if cam_lats:
            center_lat = sum(cam_lats) / len(cam_lats)
            center_lon = sum(cam_lons) / len(cam_lons)
        elif edge_positions:
            edge_lats = [p[0] for p in edge_positions]
            edge_lons = [p[1] for p in edge_positions]
            if edge_lats and edge_lons:
                center_lat = sum(edge_lats) / len(edge_lats)
                center_lon = sum(edge_lons) / len(edge_lons)

    layer_children = []
    if edge_polylines:
        layer_children.extend(edge_polylines)
    if camera_markers:
        layer_children.extend(camera_markers)
    return layer_children, cameras, [center_lat, center_lon], zoom


@callback(
    Output("user-path-distance-line", "positions"),
    Output("user-path-distance-outline", "positions"),
    Output("user-path-congestion-line", "positions"),
    Output("user-path-congestion-outline", "positions"),
    Output("user-path-start", "center"),
    Output("user-path-start", "opacity"),
    Output("user-path-end", "center"),
    Output("user-path-end", "opacity"),
    Input("user-path-store", "data"),
)
def update_user_path_line(path_data):
    distance_positions = []
    congestion_positions = []
    start_lat = None
    start_lon = None
    end_lat = None
    end_lon = None
    start_node_id = None
    end_node_id = None

    def parse_positions(items):
        positions = []
        for p in items or []:
            if isinstance(p, (list, tuple)) and len(p) == 2:
                lat = safe_float(p[0])
                lon = safe_float(p[1])
            elif isinstance(p, dict):
                lat = safe_float(p.get("latitude") or p.get("lat"))
                lon = safe_float(p.get("longitude") or p.get("lon"))
            else:
                continue
            if lat is None or lon is None:
                continue
            positions.append([lat, lon])
        return positions

    def fetch_path(use_congestion):
        try:
            resp = requests.post(
                f"{API_INTERNAL_URL}/map/path",
                json={
                    "start_node_id": start_node_id,
                    "end_node_id": end_node_id,
                    "use_congestion": use_congestion,
                },
                timeout=8,
            )
            resp.raise_for_status()
            payload = resp.json() or {}
        except Exception:
            return []
        return parse_positions(payload.get("path") or [])

    if path_data:
        start = path_data.get("start") or {}
        end = path_data.get("end") or {}
        start_lat = safe_float(start.get("lat"))
        start_lon = safe_float(start.get("lon"))
        end_lat = safe_float(end.get("lat"))
        end_lon = safe_float(end.get("lon"))
        start_node_id = path_data.get("start_node_id")
        end_node_id = path_data.get("end_node_id")

        distance_positions = parse_positions(path_data.get("path_positions") or [])
        if not distance_positions:
            distance_positions = parse_positions(path_data.get("path") or [])

    if start_node_id and end_node_id and start_node_id != end_node_id:
        fetched_distance = fetch_path(False)
        if len(fetched_distance) >= 2:
            distance_positions = fetched_distance
        fetched_congestion = fetch_path(True)
        if len(fetched_congestion) >= 2:
            congestion_positions = fetched_congestion

    if distance_positions:
        if start_lat is None or start_lon is None:
            start_lat, start_lon = distance_positions[0]
        if end_lat is None or end_lon is None:
            end_lat, end_lon = distance_positions[-1]
    elif congestion_positions:
        if start_lat is None or start_lon is None:
            start_lat, start_lon = congestion_positions[0]
        if end_lat is None or end_lon is None:
            end_lat, end_lon = congestion_positions[-1]

    if start_lat is not None and start_lon is not None and end_lat is not None and end_lon is not None:
        return (
            distance_positions,
            distance_positions,
            congestion_positions,
            congestion_positions,
            [start_lat, start_lon],
            1,
            [end_lat, end_lon],
            1,
        )

    return [], [], [], [], dash.no_update, 0, dash.no_update, 0




def handle_logout(n_clicks_admin, n_clicks_user, pathname):
    if not n_clicks_admin and not n_clicks_user:
        return dash.no_update, dash.no_update, dash.no_update, dash.no_update

    target = "/admin/login" if (pathname or "").startswith("/admin") else "/login"
    return None, None, None, target


#   AUTH FORM 
def is_valid_email(value: str) -> bool:
    if not value:
        return False
    pattern = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"
    return re.match(pattern, value.strip()) is not None


@callback(
    Output("signup-email-error", "children"),
    Input("signup-email", "value"),
)
def validate_signup_email(value):
    if not value:
        return ""
    if is_valid_email(value):
        return ""
    return "Invalid email format."


@callback(
    Output("login-password", "type"),
    Output("login-toggle-password", "className"),
    Input("login-toggle-password", "n_clicks"),
)
def toggle_login_password(n_clicks):
    if n_clicks and n_clicks % 2 == 1:
        return "text", "toggle-password show"
    return "password", "toggle-password"


@callback(
    Output("signup-password", "type"),
    Output("signup-toggle-password", "className"),
    Input("signup-toggle-password", "n_clicks"),
)
def toggle_signup_password(n_clicks):
    if n_clicks and n_clicks % 2 == 1:
        return "text", "toggle-password show"
    return "password", "toggle-password"


@callback(
    Output("signup-confirm-password", "type"),
    Output("signup-toggle-confirm", "className"),
    Input("signup-toggle-confirm", "n_clicks"),
)
def toggle_signup_confirm(n_clicks):
    if n_clicks and n_clicks % 2 == 1:
        return "text", "toggle-password show"
    return "password", "toggle-password"


@callback(
    Output("signup-confirm-msg", "children"),
    Output("signup-confirm-msg", "className"),
    Output("signup-msg-interval", "disabled"),
    Output("signup-msg-timer", "data"),
    Input("signup-password", "value"),
    Input("signup-confirm-password", "value"),
)
def validate_confirm_password(password, confirm_password):
    if not confirm_password:
        return "", "errorMsg", True, 0
    if password == confirm_password:
        return "Matching password", "errorMsg text-success", False, 0
    return "Passwords do not match.", "errorMsg text-danger", False, 0


@callback(
    Output("signup-confirm-msg", "children", allow_duplicate=True),
    Output("signup-msg-interval", "disabled", allow_duplicate=True),
    Input("signup-msg-interval", "n_intervals"),
    State("signup-confirm-msg", "children"),
    prevent_initial_call=True,
)
def hide_confirm_message(n_intervals, current_msg):
    if not n_intervals:
        return dash.no_update, dash.no_update
    if current_msg:
        return "", True
    return dash.no_update, True


# USER MAP SEARCH + DIRECTIONS

@callback(
    Output("user-map-center", "data", allow_duplicate=True),
    Output("user-map-zoom", "data", allow_duplicate=True),
    Output("user-location-search-error", "children", allow_duplicate=True),
    Input("user-geo-store", "data"),
    prevent_initial_call=True,
)
def apply_geo_position(geo):
    if not geo:
        return dash.no_update, dash.no_update, dash.no_update
    if geo.get("error"):
        return dash.no_update, dash.no_update, geo["error"]
    lat = safe_float(geo.get("lat"))
    lon = safe_float(geo.get("lon"))
    if lat is None or lon is None:
        return dash.no_update, dash.no_update, "Location unavailable."
    return {"lat": lat, "lon": lon}, 15, ""


@callback(
    Output("user-geo-request", "data"),
    Input({"type": "user-history-item", "index": "my-position"}, "n_clicks"),
    prevent_initial_call=True,
)
def request_geo_position(n_clicks):
    if not n_clicks:
        return dash.no_update
    return {"request": time.time()}


@callback(
    Output("user-map-center", "data", allow_duplicate=True),
    Output("user-map-zoom", "data", allow_duplicate=True),
    Output("user-location-search-error", "children", allow_duplicate=True),
    Output("user-location-search", "value"),
    Output("user-search-history-store", "data"),
    Output("user-path-store", "data", allow_duplicate=True),
    Input("user-location-search-btn", "n_clicks"),
    Input("user-location-search", "n_submit"),
    Input("user-location-start", "n_submit"),
    State("user-location-search", "value"),
    State("user-location-start", "value"),
    State("user-directions-open", "data"),
    State("user-search-history-store", "data"),
    State("user-map-center", "data"),
    State("user-geo-store", "data"),
    prevent_initial_call=True,
)
def search_location_on_map(
    n_clicks,
    n_submit,
    start_submit,
    query,
    start_query,
    directions_open,
    history,
    center_store,
    geo_store,
):
    if not n_clicks and not n_submit and not start_submit:
        return (
            dash.no_update,
            dash.no_update,
            dash.no_update,
            dash.no_update,
            dash.no_update,
            dash.no_update,
        )

    if not query or not query.strip():
        return (
            dash.no_update,
            dash.no_update,
            "Type a location first!",
            dash.no_update,
            dash.no_update,
            dash.no_update,
        )

    try:
        dest_result = geocode_location(query.strip())
        if not dest_result:
            return (
                dash.no_update,
                dash.no_update,
                "Location not found.",
                dash.no_update,
                dash.no_update,
                dash.no_update,
            )

        dest_lat, dest_lon, display_name = dest_result

        entry = {"title": query.strip(), "subtitle": display_name}
        history = history or []
        seen = {entry["title"].lower()}
        new_history = [entry]
        for item in history:
            title = (item or {}).get("title", "")
            if not title or title.lower() in seen:
                continue
            seen.add(title.lower())
            new_history.append(item)
        new_history = new_history[:6]

        if not directions_open:
            return (
                {"lat": dest_lat, "lon": dest_lon},
                14,
                "",
                query,
                new_history,
                dash.no_update,
            )

        start_query = (start_query or "").strip()
        if not start_query:
            return (
                dash.no_update,
                dash.no_update,
                "Choisissez un point de depart.",
                dash.no_update,
                dash.no_update,
                dash.no_update,
            )

        start_key = start_query.lower()
        if start_key in ("your location", "your position", "votre position"):
            geo_lat = safe_float((geo_store or {}).get("lat"))
            geo_lon = safe_float((geo_store or {}).get("lon"))
            if geo_lat is not None and geo_lon is not None:
                start_lat = geo_lat
                start_lon = geo_lon
            elif isinstance(center_store, dict) and center_store.get("lat") and center_store.get("lon"):
                start_lat = float(center_store["lat"])
                start_lon = float(center_store["lon"])
            else:
                return (
                    dash.no_update,
                    dash.no_update,
                    "Location unavailable.",
                    dash.no_update,
                    dash.no_update,
                    dash.no_update,
                )
        else:
            start_result = geocode_location(start_query)
            if not start_result:
                return (
                    dash.no_update,
                    dash.no_update,
                    "Depart introuvable.",
                    dash.no_update,
                    dash.no_update,
                    dash.no_update,
                )
            start_lat, start_lon, _ = start_result

        base_path_data = {
            "path": [],
            "start": {"lat": start_lat, "lon": start_lon, "label": start_query},
            "end": {"lat": dest_lat, "lon": dest_lon, "label": query},
            "start_node_id": None,
            "end_node_id": None,
        }

        center_lat = (start_lat + dest_lat) / 2.0
        center_lon = (start_lon + dest_lon) / 2.0
        dist_m = haversine_m(start_lat, start_lon, dest_lat, dest_lon)

        if dist_m <= 1000:
            zoom_level = 16
        elif dist_m <= 3000:
            zoom_level = 15
        else:
            zoom_level = 14

        try:
            start_resp = requests.get(
                f"{API_INTERNAL_URL}/map/nearest",
                params={"lat": start_lat, "lon": start_lon},
                timeout=15,
            )
            start_resp.raise_for_status()
            start_node = start_resp.json() or {}
            start_node_id = start_node.get("id")
        except Exception as e:
            msg = f"Nodes error: {e}"
            return (
                {"lat": center_lat, "lon": center_lon},
                zoom_level,
                msg,
                query,
                new_history,
                base_path_data,
            )

        try:
            end_resp = requests.get(
                f"{API_INTERNAL_URL}/map/nearest",
                params={"lat": dest_lat, "lon": dest_lon, "exclude_id": start_node_id},
                timeout=15,
            )
            end_resp.raise_for_status()
            end_node = end_resp.json() or {}
            end_node_id = end_node.get("id")
        except Exception as e:
            msg = f"Nodes error: {e}"
            return (
                {"lat": center_lat, "lon": center_lon},
                zoom_level,
                msg,
                query,
                new_history,
                base_path_data,
            )

        base_path_data["start_node_id"] = start_node_id
        base_path_data["end_node_id"] = end_node_id

        if not start_node_id or not end_node_id:
            msg = "No road nodes near your points."
            return (
                {"lat": center_lat, "lon": center_lon},
                zoom_level,
                msg,
                query,
                new_history,
                base_path_data,
                msg,
                dash.no_update,
                dash.no_update,
            )

        try:
            resp = requests.post(
                f"{API_INTERNAL_URL}/map/path",
                json={
                    "start_node_id": start_node_id,
                    "end_node_id": end_node_id,
                    "use_congestion": False,
                },
                timeout=8,
            )
            resp.raise_for_status()
            data = resp.json()
        except Exception as e:
            msg = f"Path error: {e}"
            return (
                {"lat": center_lat, "lon": center_lon},
                zoom_level,
                msg,
                query,
                new_history,
                base_path_data,
            )

        if not data.get("path"):
            data["start"] = {"lat": start_lat, "lon": start_lon, "label": start_query}
            data["end"] = {"lat": dest_lat, "lon": dest_lon, "label": query}
            data["start_node_id"] = start_node_id
            data["end_node_id"] = end_node_id
            return (
                {"lat": center_lat, "lon": center_lon},
                zoom_level,
                data.get("message") or "No path found.",
                query,
                new_history,
                data,
            )

        data["start"] = {"lat": start_lat, "lon": start_lon, "label": start_query}
        data["end"] = {"lat": dest_lat, "lon": dest_lon, "label": query}
        data["start_node_id"] = start_node_id
        data["end_node_id"] = end_node_id
        data["path_positions"] = [
            [p.get("latitude"), p.get("longitude")]
            for p in (data.get("path") or [])
            if p.get("latitude") is not None and p.get("longitude") is not None
        ]

        length_m = data.get("total_length_m", 0.0)
        total_cost = data.get("total_cost", 0.0)
        point_count = len(data.get("path_positions") or [])
        result_msg = f"Distance: {length_m} m | Cost: {total_cost} | Points: {point_count}"
        return (
            {"lat": center_lat, "lon": center_lon},
            zoom_level,
            "",
            query,
            new_history,
            data,
        )

    except Exception as e:
        return (
            dash.no_update,
            dash.no_update,
            f"Geocoding error: {e}",
            dash.no_update,
            dash.no_update,
            dash.no_update,
        )


@callback(
    Output("user-location-start", "value", allow_duplicate=True),
    Output("user-location-search", "value", allow_duplicate=True),
    Output("user-path-store", "data", allow_duplicate=True),
    Output("user-map-center", "data", allow_duplicate=True),
    Output("user-map-zoom", "data", allow_duplicate=True),
    Output("user-location-search-error", "children", allow_duplicate=True),
    Input("user-location-swap-btn", "n_clicks"),
    State("user-location-start", "value"),
    State("user-location-search", "value"),
    State("user-directions-open", "data"),
    State("user-path-store", "data"),
    prevent_initial_call=True,
)
def swap_user_locations(n_clicks, start_value, dest_value, directions_open, path_data):
    if not n_clicks or not directions_open:
        return (
            dash.no_update,
            dash.no_update,
            dash.no_update,
            dash.no_update,
            dash.no_update,
            dash.no_update,
        )

    new_start = dest_value or ""
    new_dest = start_value or ""

    new_path = None
    if isinstance(path_data, dict):
        start = dict(path_data.get("start") or {})
        end = dict(path_data.get("end") or {})
        start_node_id = path_data.get("start_node_id")
        end_node_id = path_data.get("end_node_id")

        new_path = dict(path_data)
        new_path["start"] = end
        new_path["end"] = start
        new_path["start_node_id"] = end_node_id
        new_path["end_node_id"] = start_node_id

        positions = list(reversed(new_path.get("path_positions") or []))
        if positions:
            new_path["path_positions"] = positions
        path_points = list(reversed(new_path.get("path") or []))
        if path_points:
            new_path["path"] = path_points

    center = dash.no_update
    zoom = dash.no_update
    if new_path:
        start = new_path.get("start") or {}
        end = new_path.get("end") or {}
        start_lat = safe_float(start.get("lat"))
        start_lon = safe_float(start.get("lon"))
        end_lat = safe_float(end.get("lat"))
        end_lon = safe_float(end.get("lon"))

        if (
            start_lat is None
            or start_lon is None
            or end_lat is None
            or end_lon is None
        ):
            positions = new_path.get("path_positions") or []
            if positions:
                first = positions[0]
                last = positions[-1]
                if isinstance(first, (list, tuple)) and len(first) == 2:
                    start_lat = safe_float(first[0])
                    start_lon = safe_float(first[1])
                if isinstance(last, (list, tuple)) and len(last) == 2:
                    end_lat = safe_float(last[0])
                    end_lon = safe_float(last[1])

        if (
            start_lat is not None
            and start_lon is not None
            and end_lat is not None
            and end_lon is not None
        ):
            center = {
                "lat": (start_lat + end_lat) / 2.0,
                "lon": (start_lon + end_lon) / 2.0,
            }
            dist_m = haversine_m(start_lat, start_lon, end_lat, end_lon)
            if dist_m <= 1000:
                zoom = 16
            elif dist_m <= 3000:
                zoom = 15
            else:
                zoom = 14

    return (
        new_start,
        new_dest,
        new_path if new_path is not None else dash.no_update,
        center,
        zoom,
        "",
    )


@callback(
    Output("user-search-history-list", "children"),
    Input("user-search-history-store", "data"),
    Input("user-directions-open", "data"),
)
def render_search_history(history, directions_open):
    if not history:
        history = []

    items = []
    if directions_open:
        items.append(
            html.Button(
                id={"type": "user-history-item", "index": "my-position"},
                className="user-map-history-item user-map-history-item-btn user-map-history-item-position",
                type="button",
                children=[
                    html.Div(className="user-map-history-icon user-map-history-icon-position"),
                    html.Div(
                        className="user-map-history-text",
                        children=[
                    html.Div("Your location", className="user-map-history-title"),
                    html.Div("Use current location", className="user-map-history-subtitle"),
                        ],
                    ),
                ],
            )
        )

    for item in history:
        title = (item or {}).get("title", "")
        subtitle = (item or {}).get("subtitle", "")
        items.append(
            html.Div(
                className="user-map-history-item",
                children=[
                    html.Div(className="user-map-history-icon"),
                    html.Div(
                        className="user-map-history-text",
                        children=[
                            html.Div(title, className="user-map-history-title"),
                            html.Div(subtitle, className="user-map-history-subtitle") if subtitle else None,
                        ],
                    ),
                ],
            )
        )

    if not items:
        return html.Div("No recent searches yet.", className="user-map-history-empty")

    items.append(html.Div("Other recent addresses", className="user-map-history-footer"))
    return items


# CHATBOT 

def _build_chatbot_suggestions(items):
    buttons = []
    for item in items or []:
        if not item:
            continue
        buttons.append(
            html.Button(
                item,
                id={"type": "chatbot-suggestion", "index": item},
                className="user-chat-suggestion-btn",
                type="button",
            )
        )
    return buttons


@callback(
    Output("chatbot-response-store", "data"),
    Output("chatbot-response-text", "children"),
    Output("chatbot-response-meta", "children"),
    Output("chatbot-status-pill", "children"),
    Output("chatbot-status-pill", "className"),
    Output("chatbot-suggestions", "children"),
    Output("chatbot-message", "value"),
    Output("user-path-store", "data", allow_duplicate=True),
    Output("user-map-center", "data", allow_duplicate=True),
    Output("user-map-zoom", "data", allow_duplicate=True),
    Input("chatbot-send-btn", "n_clicks"),
    Input("chatbot-message", "n_submit"),
    State("chatbot-message", "value"),
    State("user-geo-store", "data"),
    prevent_initial_call=True,
)
def ask_chatbot(n_clicks, n_submit, message, geo_store):
    if not n_clicks and not n_submit:
        return (
            dash.no_update,
            dash.no_update,
            dash.no_update,
            dash.no_update,
            dash.no_update,
            dash.no_update,
            dash.no_update,
            dash.no_update,
            dash.no_update,
            dash.no_update,
        )

    message = (message or "").strip()
    if not message:
        return (
            dash.no_update,
            "Type a question first.",
            "",
            "Traffic: unknown",
            "user-chat-status-pill neutral",
            [],
            dash.no_update,
            dash.no_update,
            dash.no_update,
            dash.no_update,
        )

    payload = {"message": message}
    geo_lat = safe_float((geo_store or {}).get("lat"))
    geo_lon = safe_float((geo_store or {}).get("lon"))
    if geo_lat is not None and geo_lon is not None:
        payload["user_lat"] = geo_lat
        payload["user_lon"] = geo_lon

    try:
        resp = requests.post(f"{API_INTERNAL_URL}/chat/ask", json=payload, timeout=20)
        resp.raise_for_status()
        data = resp.json() or {}
    except Exception as e:
        return (
            dash.no_update,
            f"Chat error: {e}",
            "",
            "Traffic: unknown",
            "user-chat-status-pill neutral",
            [],
            dash.no_update,
            dash.no_update,
            dash.no_update,
            dash.no_update,
        )

    reply = data.get("reply") or "No response."
    suggestions = _build_chatbot_suggestions(data.get("suggestions") or [])

    level = data.get("congestion_level") or data.get("camera_congestion_level")
    is_congested = data.get("is_congested")
    pill_label = "Traffic: unknown"
    pill_class = "user-chat-status-pill neutral"
    if level:
        pill_label = f"Level: {level}"
    if is_congested is True:
        pill_class = "user-chat-status-pill warn"
    elif is_congested is False:
        pill_class = "user-chat-status-pill ok"

    meta_parts = []
    if data.get("camera_code"):
        cam_name = data.get("camera_name") or data.get("camera_code")
        meta_parts.append(f"Camera: {cam_name} ({data.get('camera_code')})")
    if data.get("camera_vehicle_count") is not None:
        meta_parts.append(f"Vehicles: {data.get('camera_vehicle_count')}")
    if data.get("route_ids"):
        meta_parts.append(f"Routes: {', '.join([str(r) for r in data.get('route_ids')])}")
    if data.get("horizon_minutes") is not None:
        meta_parts.append(f"Horizon: {data.get('horizon_minutes')} min")
    meta_text = " | ".join(meta_parts)

    path_store = dash.no_update
    center = dash.no_update
    zoom = dash.no_update
    path_points = data.get("path") or []
    positions = []
    for p in path_points:
        lat = safe_float(p.get("latitude"))
        lon = safe_float(p.get("longitude"))
        if lat is None or lon is None:
            continue
        positions.append([lat, lon])

    if positions:
        start_lat, start_lon = positions[0]
        end_lat, end_lon = positions[-1]
        path_store = {
            "path": path_points,
            "path_positions": positions,
            "start": {"lat": start_lat, "lon": start_lon, "label": data.get("origin") or "Start"},
            "end": {"lat": end_lat, "lon": end_lon, "label": data.get("destination") or "Destination"},
        }
        center = {
            "lat": sum(p[0] for p in positions) / len(positions),
            "lon": sum(p[1] for p in positions) / len(positions),
        }
        zoom = 14
    else:
        cam_lat = safe_float(data.get("camera_lat"))
        cam_lon = safe_float(data.get("camera_lon"))
        if cam_lat is not None and cam_lon is not None:
            center = {"lat": cam_lat, "lon": cam_lon}
            zoom = 15

    return (
        data,
        reply,
        meta_text,
        pill_label,
        pill_class,
        suggestions,
        "",
        path_store,
        center,
        zoom,
    )


@callback(
    Output("chatbot-message", "value", allow_duplicate=True),
    Input({"type": "chatbot-suggestion", "index": ALL}, "n_clicks"),
    prevent_initial_call=True,
)
def use_chatbot_suggestion(_clicks):
    trig = ctx.triggered_id
    triggered_value = ctx.triggered[0]["value"] if ctx.triggered else None
    if not triggered_value:
        return dash.no_update
    if not trig or not isinstance(trig, dict):
        return dash.no_update
    return trig.get("index") or dash.no_update


@callback(
    Output("user-chat-shell", "className"),
    Output("chatbot-open", "data"),
    Input("chatbot-toggle-btn", "n_clicks"),
    Input("chatbot-close-btn", "n_clicks"),
    State("chatbot-open", "data"),
    prevent_initial_call=True,
)
def toggle_chat_shell(open_clicks, close_clicks, is_open):
    trig = ctx.triggered_id
    if trig == "chatbot-close-btn":
        return "user-chat-shell closed", False

    new_state = not bool(is_open)
    cls = "user-chat-shell open" if new_state else "user-chat-shell closed"
    return cls, new_state


@callback(
    Output("user-directions-open", "data"),
    Output("user-map-search-card", "className"),
    Output("user-location-directions-btn", "className"),
    Output("user-location-start", "value", allow_duplicate=True),
    Input("user-location-directions-btn", "n_clicks"),
    State("user-directions-open", "data"),
    prevent_initial_call=True,
)
def toggle_directions_panel(n_clicks, is_open):
    if not n_clicks:
        return dash.no_update, dash.no_update, dash.no_update, dash.no_update

    new_state = not bool(is_open)
    card_class = "user-map-search-card directions-open" if new_state else "user-map-search-card"
    btn_class = "user-map-directions-btn active" if new_state else "user-map-directions-btn"
    start_value = dash.no_update if new_state else ""
    return new_state, card_class, btn_class, start_value


@callback(
    Output("user-location-start", "value", allow_duplicate=True),
    Input({"type": "user-history-item", "index": ALL}, "n_clicks"),
    State("user-directions-open", "data"),
    prevent_initial_call=True,
)
def set_start_from_history(_clicks, directions_open):
    if not directions_open:
        return dash.no_update

    trig = ctx.triggered_id
    triggered_value = ctx.triggered[0]["value"] if ctx.triggered else None
    if not triggered_value:
        return dash.no_update
    if not trig or not isinstance(trig, dict):
        return dash.no_update

    if trig.get("index") == "my-position":
        return "Your location"

    return dash.no_update


@callback(
    Output("user-map-wrapper", "className"),
    Output("user-map-fullscreen", "data"),
    Output("user-map-fullscreen-btn", "children"),
    Input("user-map-fullscreen-btn", "n_clicks"),
    State("user-map-fullscreen", "data"),
    prevent_initial_call=True,
)
def toggle_user_map_fullscreen(n_clicks, is_full):
    is_full = bool(is_full)
    new_state = not is_full
    cls = "user-map-wrapper fullscreen" if new_state else "user-map-wrapper"
    label = "Exit Fullscreen" if new_state else "Fullscreen"
    return cls, new_state, label


@callback(
    Output("user-map-legend", "className"),
    Input("user-camera-card", "style"),
    Input("user-path-store", "data"),
)
def adjust_legend_position(card_style, path_data):
    has_path = False
    if path_data:
        positions = path_data.get("path_positions") or []
        if len(positions) >= 2:
            has_path = True
        elif len(path_data.get("path") or []) >= 2:
            has_path = True

    if not has_path:
        return "user-map-legend hidden"

    display = (card_style or {}).get("display")
    if display and display != "none":
        return "user-map-legend with-camera"
    return "user-map-legend"

@callback(
    Output("selected-camera", "data", allow_duplicate=True),
    Output("selected-camera-title", "children"),
    Output("selected-camera-stream", "src"),
    Output("selected-camera-stream", "style"),
    Output("selected-camera-meta", "children"),
    Output("user-camera-card", "style"),
    Input({"type": "user-camera-marker", "index": ALL}, "n_clicks"),
    State("cameras-cache", "data"),
    State("selected-camera", "data"),
    prevent_initial_call=True,
)
def select_camera_from_map(_clicks, cameras_cache, selected_camera):
    trig = ctx.triggered_id
    triggered_value = ctx.triggered[0]["value"] if ctx.triggered else None
    if not trig or not isinstance(trig, dict):
        return dash.no_update, dash.no_update, dash.no_update, dash.no_update, dash.no_update, dash.no_update
    if not triggered_value:
        return dash.no_update, dash.no_update, dash.no_update, dash.no_update, dash.no_update, dash.no_update

    code = trig.get("index") or ""
    if not code:
        return dash.no_update, "", "", {"display": "none"}, "", {"display": "none"}

    # find full cam object from cache (optional)
    cam_obj = None
    for c in (cameras_cache or []):
        c_code = c.get("camera_code") or c.get("code")
        if c_code == code:
            cam_obj = c
            break

    current_code = (selected_camera or {}).get("camera_code")
    if current_code == code:
        return None, "", "", {"display": "none"}, "", {"display": "none"}

    congestion = (cam_obj or {}).get("congestion_level")
    meta = f"Congestion: {congestion or 'N/A'}"

    stream_url = f"{API_PUBLIC_URL}/cameras/{code}/annotated-stream"
    return {"camera_code": code}, "", stream_url, {"display": "block"}, meta, {"display": "block"}


@callback(
    Output("selected-camera-stream", "src", allow_duplicate=True),
    Input("user-camera-interval", "n_intervals"),
    State("selected-camera", "data"),
    prevent_initial_call=True,
)
def refresh_user_camera_stream(n_intervals, selected_camera):
    if not selected_camera:
        return dash.no_update
    code = (selected_camera or {}).get("camera_code")
    if not code:
        return dash.no_update
    return f"{API_PUBLIC_URL}/cameras/{code}/annotated-stream?t={int(time.time() * 1000)}"



def compute_pages_to_show(total, current):
    if total <= 5:
        return list(range(1, total + 1))

    pages = [1]
    if current > 3:
        pages.append("...")

    start = max(2, current - 1)
    end = min(total - 1, current + 1)

    if current <= 3:
        end = 3
    elif current >= total - 2:
        start = total - 2

    for i in range(start, end + 1):
        pages.append(i)

    if current < total - 2:
        pages.append("...")

    pages.append(total)
    return pages


def safe_float(v):
    if v in (None, "", " "):
        return None
    try:
        value = float(v)
        if math.isnan(value):
            return None
        return value
    except (TypeError, ValueError):
        return None


def safe_int(v):
    if v in (None, "", " "):
        return None
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def haversine_m(lat1, lon1, lat2, lon2):
    radius = 6371000.0
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)

    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    return radius * (2 * math.atan2(math.sqrt(a), math.sqrt(1 - a)))


def geocode_location(query: str):
    if not query:
        return None
    url = "https://nominatim.openstreetmap.org/search"
    params = {"format": "json", "q": query.strip(), "limit": 1}
    headers = {"User-Agent": "smart-traffic-system/1.0 (dash)"}
    r = requests.get(url, params=params, headers=headers, timeout=10)
    r.raise_for_status()
    data = r.json() or []
    if not data:
        return None
    lat = float(data[0]["lat"])
    lon = float(data[0]["lon"])
    display_name = (data[0].get("display_name") or "").strip()
    return lat, lon, display_name


def nearest_node_id(nodes, lat, lon, exclude_ids=None):
    best_id = None
    best_dist = None
    exclude_ids = set(exclude_ids or [])
    for node in nodes or []:
        node_id = node.get("id")
        if node_id in exclude_ids:
            continue
        n_lat = safe_float(node.get("latitude"))
        n_lon = safe_float(node.get("longitude"))
        if n_lat is None or n_lon is None:
            continue
        dist = haversine_m(lat, lon, n_lat, n_lon)
        if best_dist is None or dist < best_dist:
            best_dist = dist
            best_id = node_id
    return best_id, best_dist


def build_camera_tile(cam, route_lookup):
    camera_code = cam.get("camera_code") or ""
    name = cam.get("name") or camera_code or "Camera"
    route_id = cam.get("route_id") or ""
    route_label = route_lookup.get(route_id, route_id or "N/A")
    is_active = cam.get("is_active") is True
    congestion = cam.get("congestion_level") or "N/A"
    vehicle_count = cam.get("vehicle_count", 0)

    stream_url = f"{API_PUBLIC_URL}/cameras/{camera_code}/annotated-stream" if camera_code else ""

    if is_active:
        live_badge = html.Div(
            className="overlay-live",
            children=[
                html.Span(className="live-dot"),
                html.Span("LIVE", className="live-text"),
            ],
        )
    else:
        live_badge = html.Div(
            className="overlay-live",
            children=[
                html.Span(
                    className="live-dot",
                    style={"background": "#94a3b8", "boxShadow": "none"},
                ),
                html.Span("OFF", className="live-text"),
            ],
        )

    return html.Div(
        className="camera-tile",
        children=[
            html.Div(
                className="camera-media",
                children=[
                    html.Img(
                        src=stream_url,
                        className="camera-video",
                        alt=f"{name} stream",
                    ),
                    html.Div(
                        className="camera-hud",
                        children=[
                            html.P(f"Vehicles: {vehicle_count}", className="hud-line"),
                            html.P(f"Congestion: {congestion}", className="hud-line"),
                        ],
                    ),
                ],
            ),
            html.Div(
                className="camera-overlay",
                children=[
                    html.Div(
                        className="overlay-top",
                        children=[
                            html.Div(
                                children=[
                                    html.Div(name, className="overlay-title"),
                                    html.Div(f"Code: {camera_code}", className="overlay-subtitle"),
                                ]
                            ),
                            live_badge,
                        ],
                    ),
                    html.Div(
                        className="overlay-body",
                        children=[
                            html.Div(f"Route : {route_label}", className="overlay-item"),
                            html.Div(
                                f"Status : {'Active' if is_active else 'Inactive'}",
                                className="overlay-item",
                            ),
                            html.Div(
                                className="actions",
                                children=[
                                    html.Button(
                                        id={"type": "open-edit-camera-modal-btn", "index": camera_code},
                                        className="btn-action btn-edit",
                                        title="Edit camera",
                                        children=html.Img(
                                            src="/assets/icons/edit.svg",
                                            alt="Edit",
                                            style={"width": "16px", "height": "16px"},
                                        ),
                                    ),
                                    html.Button(
                                        id={"type": "delete-camera-btn", "index": camera_code},
                                        className="btn-action btn-delete",
                                        title="Delete camera",
                                        children=html.Img(
                                            src="/assets/icons/delete.svg",
                                            alt="Delete",
                                            style={"width": "16px", "height": "16px"},
                                        ),
                                    ),
                                ],
                            ),
                        ],
                    ),
                ],
            ),
        ],
    )


#   ROUTES TABLE 

@callback(
    Output("routes-table-body", "children"),
    Output("routes-pagination-wrapper", "children"),
    Output("current-page", "data"),
    Input("route-search", "value"),
    Input({"type": "page-control", "index": ALL}, "n_clicks"),
    Input("routes-action-done", "children"),
    State("current-page", "data"),
)
def update_routes_table_and_pagination(search_value, page_clicks, action_done, current_page):
    try:
        resp = requests.get(f"{API_INTERNAL_URL}/routes/")
        resp.raise_for_status()
        routes = resp.json()
    except Exception as e:
        error_row = html.Tr(
            children=[
                html.Td(
                    f"Error loading routes from backend: {e}",
                    colSpan=7,
                    style={"textAlign": "center", "color": "red"},
                )
            ]
        )
        return [error_row], [], current_page or 1

    if search_value:
        s = search_value.lower()
        filtered = [
            r
            for r in routes
            if s in r["id"].lower()
            or s in r["name"].lower()
            or (r.get("description") or "").lower().find(s) != -1
        ]
    else:
        filtered = routes

    total = len(filtered)
    total_pages = max(1, math.ceil(total / PAGE_SIZE))

    triggered = ctx.triggered_id
    new_page = current_page or 1

    if isinstance(triggered, dict) and triggered.get("type") == "page-control":
        control = triggered.get("index")
        if control == "prev":
            new_page = max(1, new_page - 1)
        elif control == "next":
            new_page = min(total_pages, new_page + 1)
        else:
            try:
                num = int(control)
                if 1 <= num <= total_pages:
                    new_page = num
            except (TypeError, ValueError):
                pass
    elif triggered == "route-search":
        new_page = 1
    else:
        new_page = max(1, min(new_page, total_pages))

    start = (new_page - 1) * PAGE_SIZE
    end = start + PAGE_SIZE
    page_routes = filtered[start:end]

    if not page_routes:
        table_rows = [
            html.Tr(
                children=[html.Td("No routes found", colSpan=6, style={"textAlign": "center"})]
            )
        ]
    else:
        table_rows = []
        for r in page_routes:
            table_rows.append(
                html.Tr(
                    children=[
                        html.Td(r["id"]),
                        html.Td(r["name"]),
                        html.Td(r.get("length_km") or ""),
                        html.Td(r.get("lanes") or ""),
                        html.Td(r.get("description") or ""),
                        html.Td(
                            html.Div(
                                className="actions",
                                children=[
                                    html.Button(
                                        id={"type": "open-edit-route-modal-btn", "index": r["id"]},
                                        className="btn-action btn-edit",
                                        title="Edit route",
                                        children=html.Img(
                                            src="/assets/icons/edit.svg",
                                            alt="Edit",
                                            style={"width": "16px", "height": "16px"},
                                        ),
                                    ),
                                    html.Button(
                                        id={"type": "delete-route-btn", "index": r["id"]},
                                        className="btn-action btn-delete",
                                        title="Delete route",
                                        children=html.Img(
                                            src="/assets/icons/delete.svg",
                                            alt="Delete",
                                            style={"width": "16px", "height": "16px"},
                                        ),
                                    ),
                                ],
                            )
                        ),
                    ]
                )
            )

    if total <= PAGE_SIZE:
        pagination_children = []
    else:
        pages_to_show = compute_pages_to_show(total_pages, new_page)
        pagination_children = html.Nav(
            children=[
                html.Ul(
                    className="pagination",
                    children=[
                        html.Li(
                            className="page-item disabled" if new_page == 1 else "page-item",
                            children=html.Button(
                                "Previous",
                                className="page-link",
                                id={"type": "page-control", "index": "prev"},
                            ),
                        ),
                        *[
                            html.Li(
                                className=(
                                    "page-item disabled"
                                    if p == "..."
                                    else "page-item active"
                                    if p == new_page
                                    else "page-item"
                                ),
                                children=(
                                    html.Span("...", className="page-link")
                                    if p == "..."
                                    else html.Button(
                                        str(p),
                                        className="page-link",
                                        id={"type": "page-control", "index": p},
                                    )
                                ),
                            )
                            for p in pages_to_show
                        ],
                        html.Li(
                            className="page-item disabled" if new_page == total_pages else "page-item",
                            children=html.Button(
                                "Next",
                                className="page-link",
                                id={"type": "page-control", "index": "next"},
                            ),
                        ),
                    ],
                )
            ]
        )

    return table_rows, pagination_children, new_page





#   CAMERAS GRID

@callback(
    Output("cameras-tiles", "children"),
    Output("cameras-pagination-wrapper", "children"),
    Output("cameras-current-page", "data"),
    Input("cameras-interval", "n_intervals"),
    Input("cameras-action-done", "children"),
    Input({"type": "cameras-page-control", "index": ALL}, "n_clicks"),
    Input("cameras-search", "value"),
    State("cameras-current-page", "data"),
)
def update_camera_tiles(n_intervals, action_done, page_clicks, search_value, current_page):
    try:
        resp = requests.get(f"{API_INTERNAL_URL}/cameras/", timeout=3)
        resp.raise_for_status()
        cameras = resp.json()
    except Exception as e:
        error_tiles = [
            html.Div(
                className="camera-tile",
                children=[
                    html.Div(
                        className="camera-media",
                        children=[
                            html.Div(
                                f"Error loading cameras: {e}",
                                style={"color": "white", "padding": "1rem", "textAlign": "center"},
                            )
                        ],
                    )
                ],
            )
        ]
        return error_tiles, [], current_page or 1

    route_lookup = {}
    try:
        routes_resp = requests.get(f"{API_INTERNAL_URL}/routes/", timeout=3)
        routes_resp.raise_for_status()
        route_lookup = {r["id"]: (r.get("name") or r["id"]) for r in routes_resp.json()}
    except Exception:
        route_lookup = {}

    if search_value:
        term = search_value.lower()
        cameras = [
            cam
            for cam in cameras
            if term in (cam.get("camera_code") or "").lower()
            or term in (cam.get("name") or "").lower()
            or term in (cam.get("route_id") or "").lower()
            or term in (cam.get("source_url") or "").lower()
        ]

    page_size = 6
    total = len(cameras)
    total_pages = max(1, math.ceil(total / page_size))

    triggered = ctx.triggered_id
    new_page = current_page or 1

    if isinstance(triggered, dict) and triggered.get("type") == "cameras-page-control":
        control = triggered.get("index")
        if control == "prev":
            new_page = max(1, new_page - 1)
        elif control == "next":
            new_page = min(total_pages, new_page + 1)
        else:
            try:
                num = int(control)
                if 1 <= num <= total_pages:
                    new_page = num
            except (TypeError, ValueError):
                pass
    elif triggered == "cameras-search":
        new_page = 1
    else:
        new_page = max(1, min(new_page, total_pages))

    start = (new_page - 1) * page_size
    end = start + page_size
    page_cameras = cameras[start:end]

    tiles = [build_camera_tile(cam, route_lookup) for cam in page_cameras]
    if new_page == total_pages:
        tiles.append(
            html.Div(
                className="camera-tile add-tile",
                children=[
                    html.Button(
                        "+",
                        id="open-add-camera-modal-btn",
                        className="add-circle-btn",
                        type="button",
                    ),
                    html.Div("Add camera", className="add-tile-label"),
                ],
            )
        )
    if not tiles:
        tiles = [
            html.Div(
                className="camera-tile add-tile",
                children=[
                    html.Button(
                        "+",
                        id="open-add-camera-modal-btn",
                        className="add-circle-btn",
                        type="button",
                    ),
                    html.Div("Add camera", className="add-tile-label"),
                ],
            )
        ]
        return tiles, [], new_page

    if total <= page_size:
        pagination_children = []
    else:
        pages_to_show = compute_pages_to_show(total_pages, new_page)
        pagination_children = html.Nav(
            children=[
                html.Ul(
                    className="pagination",
                    children=[
                        html.Li(
                            className="page-item disabled" if new_page == 1 else "page-item",
                            children=html.Button(
                                "Previous",
                                className="page-link",
                                id={"type": "cameras-page-control", "index": "prev"},
                            ),
                        ),
                        *[
                            html.Li(
                                className=(
                                    "page-item disabled"
                                    if p == "..."
                                    else "page-item active"
                                    if p == new_page
                                    else "page-item"
                                ),
                                children=(
                                    html.Span("...", className="page-link")
                                    if p == "..."
                                    else html.Button(
                                        str(p),
                                        className="page-link",
                                        id={"type": "cameras-page-control", "index": p},
                                    )
                                ),
                            )
                            for p in pages_to_show
                        ],
                        html.Li(
                            className="page-item disabled" if new_page == total_pages else "page-item",
                            children=html.Button(
                                "Next",
                                className="page-link",
                                id={"type": "cameras-page-control", "index": "next"},
                            ),
                        ),
                    ],
                )
            ]
        )

    return tiles, pagination_children, new_page



#   ROUTES MODALS

@callback(
    Output("add-route-modal", "className"),
    Input("open-add-route-modal-btn", "n_clicks"),
    Input("close-add-route-modal-btn", "n_clicks"),
    Input("cancel-add-route-modal-btn", "n_clicks"),
    Input("confirm-add-route-modal-btn", "n_clicks"),
    prevent_initial_call=True,
)
def toggle_add_route_modal(open_n, close_n, cancel_n, confirm_n):
    trig = ctx.triggered_id
    if trig == "open-add-route-modal-btn" and open_n:
        return "modal-overlay"
    return "modal-overlay hidden"


@callback(
    Output("edit-route-modal", "className"),
    Output("edit-route-id", "value"),
    Output("edit-route-name", "value"),
    Output("edit-route-length", "value"),
    Output("edit-route-lanes", "value"),
    Output("edit-route-description", "value"),
    Input({"type": "open-edit-route-modal-btn", "index": ALL}, "n_clicks"),
    Input("close-edit-route-modal-btn", "n_clicks"),
    Input("cancel-edit-route-modal-btn", "n_clicks"),
    Input("confirm-edit-route-modal-btn", "n_clicks"),
    prevent_initial_call=True,
)
def toggle_edit_route_modal(open_clicks, close_n, cancel_n, confirm_n):
    trig = ctx.triggered_id
    triggered_value = ctx.triggered[0]["value"] if ctx.triggered else None

    if isinstance(trig, dict) and trig.get("type") == "open-edit-route-modal-btn":
        if not triggered_value:
            return "modal-overlay hidden", "", "", "", "", ""

        route_id = trig.get("index")
        try:
            resp = requests.get(f"{API_INTERNAL_URL}/routes/{route_id}")
            resp.raise_for_status()
            r = resp.json()
        except Exception:
            return "modal-overlay", route_id, "", "", "", ""

        return (
            "modal-overlay",
            r["id"],
            r["name"],
            r.get("length_km") or "",
            r.get("lanes") or "",
            r.get("description") or "",
        )

    return "modal-overlay hidden", "", "", "", "", ""


@callback(
    Output("routes-action-done", "children"),
    Output("routes-feedback-modal", "className", allow_duplicate=True),
    Output("routes-feedback-message", "children", allow_duplicate=True),
    Output("routes-feedback-status", "data", allow_duplicate=True),
    Output("routes-feedback-autoclose", "disabled", allow_duplicate=True),
    Output("routes-feedback-autoclose", "n_intervals", allow_duplicate=True),
    Input("confirm-add-route-modal-btn", "n_clicks"),
    Input("confirm-edit-route-modal-btn", "n_clicks"),
    State("add-route-id", "value"),
    State("add-route-name", "value"),
    State("add-route-length", "value"),
    State("add-route-lanes", "value"),
    State("add-route-description", "value"),
    State("edit-route-id", "value"),
    State("edit-route-name", "value"),
    State("edit-route-length", "value"),
    State("edit-route-lanes", "value"),
    State("edit-route-description", "value"),
    prevent_initial_call=True,
)
def routes_crud_actions(
    add_click,
    edit_click,
    add_id,
    add_name,
    add_length,
    add_lanes,
    add_desc,
    edit_id,
    edit_name,
    edit_length,
    edit_lanes,
    edit_desc,
):
    trig = ctx.triggered_id
    triggered_value = ctx.triggered[0]["value"] if ctx.triggered else None

    # ADD
    if trig == "confirm-add-route-modal-btn" and triggered_value:
        if not add_id or not add_name:
            return str(time.time()), dash.no_update, dash.no_update, dash.no_update, dash.no_update, dash.no_update

        payload = {"id": add_id, "name": add_name}
        length_val = safe_float(add_length)
        lanes_val = safe_int(add_lanes)

        if length_val is not None:
            payload["length_km"] = length_val
        if lanes_val is not None:
            payload["lanes"] = lanes_val
        if add_desc not in (None, "", " "):
            payload["description"] = add_desc

        ok = False
        err_detail = None
        try:
            resp = requests.post(f"{API_INTERNAL_URL}/routes/", json=payload, timeout=2)
            ok = 200 <= resp.status_code < 300
            if not ok:
                if resp.headers.get("content-type", "").startswith("application/json"):
                    err_detail = resp.json().get("detail")
                else:
                    err_detail = resp.text
        except Exception as e:
            err_detail = str(e)
            ok = False

        if ok:
            return (
                str(time.time()),
                "modal-overlay swal-overlay swal--success",
                f"Route {add_id} created successfully.",
                "success",
                False,
                0,
            )
        message = f"Failed to create route {add_id}."
        if err_detail:
            message = f"{message} {err_detail}"
        return (
            str(time.time()),
            "modal-overlay swal-overlay swal--error",
            message,
            "error",
            True,
            0,
        )

    # EDIT
    if trig == "confirm-edit-route-modal-btn" and triggered_value:
        if not edit_id:
            return str(time.time()), dash.no_update, dash.no_update, dash.no_update, dash.no_update, dash.no_update

        payload = {}
        if edit_name not in (None, "", " "):
            payload["name"] = edit_name

        length_val = safe_float(edit_length)
        if length_val is not None:
            payload["length_km"] = length_val

        lanes_val = safe_int(edit_lanes)
        if lanes_val is not None:
            payload["lanes"] = lanes_val

        if edit_desc not in (None, "", " "):
            payload["description"] = edit_desc

        if payload:
            ok = False
            err_detail = None
            try:
                resp = requests.put(f"{API_INTERNAL_URL}/routes/{edit_id}", json=payload, timeout=2)
                ok = 200 <= resp.status_code < 300
                if not ok:
                    if resp.headers.get("content-type", "").startswith("application/json"):
                        err_detail = resp.json().get("detail")
                    else:
                        err_detail = resp.text
            except Exception as e:
                err_detail = str(e)
                ok = False

            if ok:
                return (
                    str(time.time()),
                    "modal-overlay swal-overlay swal--success",
                    f"Route {edit_id} updated successfully.",
                    "success",
                    False,
                    0,
                )
            message = f"Failed to update route {edit_id}."
            if err_detail:
                message = f"{message} {err_detail}"
            return (
                str(time.time()),
                "modal-overlay swal-overlay swal--error",
                message,
                "error",
                True,
                0,
            )

        return str(time.time()), dash.no_update, dash.no_update, dash.no_update, dash.no_update, dash.no_update

    return dash.no_update, dash.no_update, dash.no_update, dash.no_update, dash.no_update, dash.no_update


@callback(
    Output("confirm-delete-route-modal", "className"),
    Output("confirm-delete-route-subtitle", "children"),
    Output("pending-delete-route-id", "data"),
    Input({"type": "delete-route-btn", "index": ALL}, "n_clicks"),
    prevent_initial_call=True,
)
def prompt_delete_route(delete_clicks):
    trig = ctx.triggered_id
    triggered_value = ctx.triggered[0]["value"] if ctx.triggered else None

    if isinstance(trig, dict) and trig.get("type") == "delete-route-btn" and triggered_value:
        route_id = trig.get("index")
        return (
            "modal-overlay swal-overlay",
            f"You won't be able to revert this! (Route: {route_id})",
            route_id,
        )

    return dash.no_update, dash.no_update, dash.no_update


@callback(
    Output("confirm-delete-route-modal", "className", allow_duplicate=True),
    Output("pending-delete-route-id", "data", allow_duplicate=True),
    Input("cancel-delete-route-modal-btn", "n_clicks"),
    prevent_initial_call=True,
)
def close_delete_route_modal(cancel_n):
    if not cancel_n:
        return dash.no_update, dash.no_update
    return "modal-overlay hidden swal-overlay", None


@callback(
    Output("routes-action-done", "children", allow_duplicate=True),
    Output("confirm-delete-route-modal", "className", allow_duplicate=True),
    Output("pending-delete-route-id", "data", allow_duplicate=True),
    Output("routes-feedback-modal", "className", allow_duplicate=True),
    Output("routes-feedback-message", "children", allow_duplicate=True),
    Output("routes-feedback-status", "data", allow_duplicate=True),
    Output("routes-feedback-autoclose", "disabled", allow_duplicate=True),
    Output("routes-feedback-autoclose", "n_intervals", allow_duplicate=True),
    Input("confirm-delete-route-modal-btn", "n_clicks"),
    State("pending-delete-route-id", "data"),
    prevent_initial_call=True,
)
def confirm_delete_route(n, pending_route_id):
    if not n or not pending_route_id:
        return (
            dash.no_update,
            dash.no_update,
            dash.no_update,
            dash.no_update,
            dash.no_update,
            dash.no_update,
            dash.no_update,
            dash.no_update,
        )

    ok = False
    try:
        resp = requests.delete(f"{API_INTERNAL_URL}/routes/{pending_route_id}", timeout=2)
        ok = resp.status_code in (200, 204)
    except Exception:
        ok = False

    if ok:
        return (
            str(time.time()),
            "modal-overlay hidden swal-overlay",
            None,
            "modal-overlay swal-overlay swal--success",
            f"Route {pending_route_id} deleted successfully.",
            "success",
            False,
            0,
        )

    return (
        str(time.time()),
        "modal-overlay hidden swal-overlay",
        None,
        "modal-overlay swal-overlay swal--error",
        f"Failed to delete route {pending_route_id}.",
        "error",
        True,
        0,
    )


@callback(
    Output("routes-feedback-modal", "className", allow_duplicate=True),
    Output("routes-feedback-status", "data", allow_duplicate=True),
    Output("routes-feedback-autoclose", "disabled", allow_duplicate=True),
    Output("routes-feedback-autoclose", "n_intervals", allow_duplicate=True),
    Input("ok-routes-feedback-modal-btn", "n_clicks"),
    prevent_initial_call=True,
)
def close_routes_feedback_modal(ok_n):
    if not ok_n:
        return dash.no_update, dash.no_update, dash.no_update, dash.no_update
    return "modal-overlay hidden swal-overlay", None, True, 0


@callback(
    Output("routes-feedback-modal", "className", allow_duplicate=True),
    Output("routes-feedback-status", "data", allow_duplicate=True),
    Output("routes-feedback-autoclose", "disabled", allow_duplicate=True),
    Input("routes-feedback-autoclose", "n_intervals"),
    State("routes-feedback-modal", "className"),
    State("routes-feedback-status", "data"),
    prevent_initial_call=True,
)
def autoclose_routes_feedback(n, modal_class, status):
    if not n:
        return dash.no_update, dash.no_update, dash.no_update

    is_open = modal_class and ("hidden" not in modal_class)
    if is_open and status == "success":
        return "modal-overlay hidden swal-overlay", None, True

    return dash.no_update, dash.no_update, dash.no_update


#   CAMERAS MODALS + CRUD

@callback(
    Output("add-camera-modal", "className"),
    Input("open-add-camera-modal-btn", "n_clicks"),
    Input("close-add-camera-modal-btn", "n_clicks"),
    Input("cancel-add-camera-modal-btn", "n_clicks"),
    Input("confirm-add-camera-modal-btn", "n_clicks"),
    prevent_initial_call=True,
)
def toggle_add_camera_modal(open_n, close_n, cancel_n, confirm_n):
    trig = ctx.triggered_id
    if trig == "open-add-camera-modal-btn" and open_n:
        return "modal-overlay"
    return "modal-overlay hidden"


@callback(
    Output("edit-camera-modal", "className"),
    Output("edit-camera-code", "value"),
    Output("edit-camera-name", "value"),
    Output("edit-camera-route-id", "value"),
    Output("edit-camera-source-type", "value"),
    Output("edit-camera-source-url", "value"),
    Output("edit-camera-lat", "value"),
    Output("edit-camera-lon", "value"),
    Output("edit-camera-active", "value"),
    Input({"type": "open-edit-camera-modal-btn", "index": ALL}, "n_clicks"),
    Input("close-edit-camera-modal-btn", "n_clicks"),
    Input("cancel-edit-camera-modal-btn", "n_clicks"),
    Input("confirm-edit-camera-modal-btn", "n_clicks"),
    prevent_initial_call=True,
)
def toggle_edit_camera_modal(open_clicks, close_n, cancel_n, confirm_n):
    trig = ctx.triggered_id
    triggered_value = ctx.triggered[0]["value"] if ctx.triggered else None

    if isinstance(trig, dict) and trig.get("type") == "open-edit-camera-modal-btn":
        if triggered_value is None or not triggered_value:
            return (dash.no_update,) * 9

        camera_code = trig.get("index")
        try:
            resp = requests.get(f"{API_INTERNAL_URL}/cameras/{camera_code}", timeout=2)
            resp.raise_for_status()
            cam = resp.json()
        except Exception:
            return "modal-overlay", camera_code, "", "", None, "", None, None, None

        return (
            "modal-overlay",
            cam.get("camera_code") or camera_code,
            cam.get("name") or "",
            cam.get("route_id") or "",
            cam.get("source_type") or None,
            cam.get("source_url") or "",
            cam.get("location_lat"),
            cam.get("location_lon"),
            cam.get("is_active") if cam.get("is_active") is not None else None,
        )

    if trig in (
        "close-edit-camera-modal-btn",
        "cancel-edit-camera-modal-btn",
        "confirm-edit-camera-modal-btn",
    ) and triggered_value:
        return "modal-overlay hidden", "", "", "", None, "", None, None, None

    return (dash.no_update,) * 9


@callback(
    Output("cameras-action-done", "children", allow_duplicate=True),
    Output("cameras-feedback-modal", "className", allow_duplicate=True),
    Output("cameras-feedback-message", "children", allow_duplicate=True),
    Output("cameras-feedback-status", "data", allow_duplicate=True),
    Output("cameras-feedback-autoclose", "disabled", allow_duplicate=True),
    Output("cameras-feedback-autoclose", "n_intervals", allow_duplicate=True),
    Input("confirm-edit-camera-modal-btn", "n_clicks"),
    State("edit-camera-code", "value"),
    State("edit-camera-name", "value"),
    State("edit-camera-route-id", "value"),
    State("edit-camera-source-type", "value"),
    State("edit-camera-source-url", "value"),
    State("edit-camera-lat", "value"),
    State("edit-camera-lon", "value"),
    State("edit-camera-active", "value"),
    prevent_initial_call=True,
)
def cameras_update_delete_actions(
    edit_click,
    camera_code,
    name,
    route_id,
    source_type,
    source_url,
    location_lat,
    location_lon,
    is_active,
):
    trig = ctx.triggered_id
    triggered_value = ctx.triggered[0]["value"] if ctx.triggered else None

    if trig == "confirm-edit-camera-modal-btn" and triggered_value:
        if not camera_code:
            return str(time.time()), dash.no_update, dash.no_update, dash.no_update, dash.no_update, dash.no_update

        payload = {}
        if name not in (None, "", " "):
            payload["name"] = name
        if route_id not in (None, "", " "):
            payload["route_id"] = route_id
        if source_type not in (None, "", " "):
            payload["source_type"] = source_type
        if source_url not in (None, "", " "):
            payload["source_url"] = source_url
        lat_val = safe_float(location_lat)
        lon_val = safe_float(location_lon)
        if lat_val is not None:
            payload["location_lat"] = lat_val
        if lon_val is not None:
            payload["location_lon"] = lon_val
        if is_active is not None:
            payload["is_active"] = bool(is_active)

        if payload:
            ok = False
            try:
                resp = requests.put(f"{API_INTERNAL_URL}/cameras/{camera_code}", json=payload, timeout=2)
                ok = 200 <= resp.status_code < 300
            except Exception:
                ok = False

            if ok:
                return (
                    str(time.time()),
                    "modal-overlay swal-overlay swal--success",
                    f"Camera {camera_code} updated successfully.",
                    "success",
                    False,
                    0,
                )

            return (
                str(time.time()),
                "modal-overlay swal-overlay swal--error",
                f"Failed to update camera {camera_code}.",
                "error",
                True,
                0,
            )

        return str(time.time()), dash.no_update, dash.no_update, dash.no_update, dash.no_update, dash.no_update

    return dash.no_update, dash.no_update, dash.no_update, dash.no_update, dash.no_update, dash.no_update


@callback(
    Output("cameras-action-done", "children"),
    Output("cameras-feedback-modal", "className", allow_duplicate=True),
    Output("cameras-feedback-message", "children", allow_duplicate=True),
    Output("cameras-feedback-status", "data", allow_duplicate=True),
    Output("cameras-feedback-autoclose", "disabled", allow_duplicate=True),
    Output("cameras-feedback-autoclose", "n_intervals", allow_duplicate=True),
    Input("confirm-add-camera-modal-btn", "n_clicks"),
    State("add-camera-code", "value"),
    State("add-camera-name", "value"),
    State("add-camera-route-id", "value"),
    State("add-camera-source-type", "value"),
    State("add-camera-source-url", "value"),
    State("add-camera-lat", "value"),
    State("add-camera-lon", "value"),
    State("add-camera-active", "value"),
    prevent_initial_call=True,
)
def create_camera(n, code, name, route_id, source_type, source_url, location_lat, location_lon, is_active):
    if not n:
        return dash.no_update, dash.no_update, dash.no_update, dash.no_update, dash.no_update, dash.no_update

    if not code or not name or not route_id or not source_type or not source_url or is_active is None:
        return (
            str(time.time()),
            "modal-overlay swal-overlay swal--error",
            "Please fill all required camera fields.",
            "error",
            True,
            0,
        )

    payload = {
        "camera_code": code,
        "name": name,
        "route_id": route_id,
        "source_type": source_type,
        "source_url": source_url,
        "is_active": bool(is_active),
    }
    lat_val = safe_float(location_lat)
    lon_val = safe_float(location_lon)
    if lat_val is not None:
        payload["location_lat"] = lat_val
    if lon_val is not None:
        payload["location_lon"] = lon_val

    ok = False
    err_detail = None
    try:
        resp = requests.post(f"{API_INTERNAL_URL}/cameras/", json=payload, timeout=2)
        ok = 200 <= resp.status_code < 300
        if not ok:
            if resp.headers.get("content-type", "").startswith("application/json"):
                err_detail = resp.json().get("detail")
            else:
                err_detail = resp.text
    except Exception as e:
        err_detail = str(e)
        ok = False

    if ok:
        return (
            str(time.time()),
            "modal-overlay swal-overlay swal--success",
            f"Camera {code} created successfully.",
            "success",
            False,
            0,
        )

    message = f"Failed to create camera {code}."
    if err_detail:
        message = f"{message} {err_detail}"
    return (
        str(time.time()),
        "modal-overlay swal-overlay swal--error",
        message,
        "error",
        True,
        0,
    )


@callback(
    Output("confirm-delete-camera-modal", "className"),
    Output("confirm-delete-camera-subtitle", "children"),
    Output("pending-delete-camera-code", "data"),
    Input({"type": "delete-camera-btn", "index": ALL}, "n_clicks"),
    prevent_initial_call=True,
)
def prompt_delete_camera(delete_clicks):
    trig = ctx.triggered_id
    triggered_value = ctx.triggered[0]["value"] if ctx.triggered else None

    if isinstance(trig, dict) and trig.get("type") == "delete-camera-btn" and triggered_value:
        camera_code = trig.get("index")
        return (
            "modal-overlay swal-overlay",
            f"You won't be able to revert this! (Camera: {camera_code})",
            camera_code,
        )

    return dash.no_update, dash.no_update, dash.no_update


@callback(
    Output("confirm-delete-camera-modal", "className", allow_duplicate=True),
    Output("pending-delete-camera-code", "data", allow_duplicate=True),
    Input("cancel-delete-camera-modal-btn", "n_clicks"),
    prevent_initial_call=True,
)
def close_delete_camera_modal(cancel_n):
    if not cancel_n:
        return dash.no_update, dash.no_update
    return "modal-overlay hidden swal-overlay", None


@callback(
    Output("cameras-action-done", "children", allow_duplicate=True),
    Output("confirm-delete-camera-modal", "className", allow_duplicate=True),
    Output("pending-delete-camera-code", "data", allow_duplicate=True),
    Output("cameras-feedback-modal", "className", allow_duplicate=True),
    Output("cameras-feedback-message", "children", allow_duplicate=True),
    Output("cameras-feedback-status", "data", allow_duplicate=True),
    Output("cameras-feedback-autoclose", "disabled", allow_duplicate=True),
    Output("cameras-feedback-autoclose", "n_intervals", allow_duplicate=True),
    Input("confirm-delete-camera-modal-btn", "n_clicks"),
    State("pending-delete-camera-code", "data"),
    prevent_initial_call=True,
)
def confirm_delete_camera(n, pending_camera_code):
    if not n or not pending_camera_code:
        return (
            dash.no_update,
            dash.no_update,
            dash.no_update,
            dash.no_update,
            dash.no_update,
            dash.no_update,
            dash.no_update,
            dash.no_update,
        )

    ok = False
    try:
        resp = requests.delete(f"{API_INTERNAL_URL}/cameras/{pending_camera_code}", timeout=2)
        ok = resp.status_code in (200, 204)
    except Exception:
        ok = False

    if ok:
        return (
            str(time.time()),
            "modal-overlay hidden swal-overlay",
            None,
            "modal-overlay swal-overlay swal--success",
            f"Camera {pending_camera_code} deleted successfully.",
            "success",
            False,
            0,
        )

    return (
        str(time.time()),
        "modal-overlay hidden swal-overlay",
        None,
        "modal-overlay swal-overlay swal--error",
        f"Failed to delete camera {pending_camera_code}.",
        "error",
        True,
        0,
    )


@callback(
    Output("cameras-feedback-modal", "className", allow_duplicate=True),
    Output("cameras-feedback-status", "data", allow_duplicate=True),
    Output("cameras-feedback-autoclose", "disabled", allow_duplicate=True),
    Output("cameras-feedback-autoclose", "n_intervals", allow_duplicate=True),
    Input("ok-cameras-feedback-modal-btn", "n_clicks"),
    prevent_initial_call=True,
)
def close_cameras_feedback_modal(ok_n):
    if not ok_n:
        return dash.no_update, dash.no_update, dash.no_update, dash.no_update
    return "modal-overlay hidden swal-overlay", None, True, 0


@callback(
    Output("cameras-feedback-modal", "className", allow_duplicate=True),
    Output("cameras-feedback-status", "data", allow_duplicate=True),
    Output("cameras-feedback-autoclose", "disabled", allow_duplicate=True),
    Input("cameras-feedback-autoclose", "n_intervals"),
    State("cameras-feedback-modal", "className"),
    State("cameras-feedback-status", "data"),
    prevent_initial_call=True,
)
def autoclose_cameras_feedback(n, modal_class, status):
    if not n:
        return dash.no_update, dash.no_update, dash.no_update

    is_open = modal_class and ("hidden" not in modal_class)
    if is_open and status == "success":
        return "modal-overlay hidden swal-overlay", None, True

    return dash.no_update, dash.no_update, dash.no_update

#   USERS TABLE


@callback(
    Output("users-table-body", "children"),
    Output("users-pagination-wrapper", "children"),
    Output("users-current-page", "data"),
    Input("users-search", "value"),
    Input({"type": "users-page-control", "index": ALL}, "n_clicks"),
    Input("url", "pathname"),
    State("users-current-page", "data"),
)
def update_users_table(search_value, page_clicks, pathname, current_page):
    if pathname != "/admin/users":
        return dash.no_update, dash.no_update, dash.no_update

    try:
        resp = requests.get(f"{API_INTERNAL_URL}/users/", timeout=3)
        resp.raise_for_status()
        users = resp.json() or []
    except Exception as e:
        error_row = html.Tr(
            children=[
                html.Td(
                    f"Error loading users from backend: {e}",
                    colSpan=6,
                    style={"textAlign": "center", "color": "red"},
                )
            ]
        )
        return [error_row], [], current_page or 1

    filtered = [u for u in users if (u.get("role") or "").lower() != "admin"]

    if search_value:
        s = search_value.lower()
        filtered = [
            u
            for u in filtered
            if s in str(u.get("id") or "").lower()
            or s in (u.get("username") or "").lower()
            or s in (u.get("email") or "").lower()
        ]

    total = len(filtered)
    total_pages = max(1, math.ceil(total / PAGE_SIZE))

    triggered = ctx.triggered_id
    new_page = current_page or 1

    if isinstance(triggered, dict) and triggered.get("type") == "users-page-control":
        control = triggered.get("index")
        if control == "prev":
            new_page = max(1, new_page - 1)
        elif control == "next":
            new_page = min(total_pages, new_page + 1)
        else:
            try:
                num = int(control)
                if 1 <= num <= total_pages:
                    new_page = num
            except (TypeError, ValueError):
                pass
    elif triggered in ("users-search", "url"):
        new_page = 1
    else:
        new_page = max(1, min(new_page, total_pages))

    start = (new_page - 1) * PAGE_SIZE
    end = start + PAGE_SIZE
    page_users = filtered[start:end]

    if not page_users:
        table_rows = [
            html.Tr(
                children=[html.Td("No users found", colSpan=6, style={"textAlign": "center"})]
            )
        ]
    else:
        table_rows = []
        for u in page_users:
            is_active = u.get("is_active")
            active_label = "Yes" if is_active is True else "No" if is_active is False else ""
            table_rows.append(
                html.Tr(
                    children=[
                        html.Td(u.get("id") or ""),
                        html.Td(u.get("username") or ""),
                        html.Td(u.get("email") or ""),
                        html.Td(u.get("role") or ""),
                        html.Td(active_label),
                        html.Td(u.get("created_at") or ""),
                    ]
                )
            )

    if total <= PAGE_SIZE:
        pagination_children = []
    else:
        pages_to_show = compute_pages_to_show(total_pages, new_page)
        pagination_children = html.Nav(
            children=[
                html.Ul(
                    className="pagination",
                    children=[
                        html.Li(
                            className="page-item disabled" if new_page == 1 else "page-item",
                            children=html.Button(
                                "Previous",
                                className="page-link",
                                id={"type": "users-page-control", "index": "prev"},
                            ),
                        ),
                        *[
                            html.Li(
                                className=(
                                    "page-item disabled"
                                    if p == "..."
                                    else "page-item active"
                                    if p == new_page
                                    else "page-item"
                                ),
                                children=(
                                    html.Span("...", className="page-link")
                                    if p == "..."
                                    else html.Button(
                                        str(p),
                                        className="page-link",
                                        id={"type": "users-page-control", "index": p},
                                    )
                                ),
                            )
                            for p in pages_to_show
                        ],
                        html.Li(
                            className="page-item disabled"
                            if new_page == total_pages
                            else "page-item",
                            children=html.Button(
                                "Next",
                                className="page-link",
                                id={"type": "users-page-control", "index": "next"},
                            ),
                        ),
                    ],
                )
            ]
        )

    return table_rows, pagination_children, new_page

