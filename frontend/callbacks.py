import math
import re
import time
import requests

import dash
import plotly.graph_objects as go
from dash import callback, ctx, dcc, html
from dash.dependencies import Input, Output, State, ALL

from config import API_AUTH_URL, API_INTERNAL_URL, API_PUBLIC_URL, PAGE_SIZE


# =========================
#   UI: SIDEBARS / NAV
# =========================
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
    Output("user-side-nav", "className"),
    Output("user-sidebar-toggle-icon", "src"),
    Output("user-app-shell", "className"),
    Input("user-sidebar-toggle", "n_clicks"),
)
def toggle_user_sidebar(n_clicks):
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
    Input("url", "pathname"),
)
def switch_admin_pages(pathname):
    if pathname == "/admin/cameras":
        return {"display": "none"}, {"display": "block"}
    return {"display": "block"}, {"display": "none"}


@callback(
    Output("nav-routes", "className"),
    Output("nav-cameras", "className"),
    Input("url", "pathname"),
)
def set_active_link(pathname):
    routes_active = pathname in ("/admin/routes", "/admin", "/admin/")
    cameras_active = pathname == "/admin/cameras"
    return (
        "menu-link active" if routes_active else "menu-link",
        "menu-link active" if cameras_active else "menu-link",
    )


@callback(
    Output("nav-user-home", "className"),
    Input("url", "pathname"),
)
def set_active_user_link(pathname):
    is_active = pathname in ("/user", "/user/", "/user/home")
    return "menu-link active" if is_active else "menu-link"


@callback(
    Output("signup-title", "children"),
    Input("url", "pathname"),
)
def set_signup_title(pathname):
    if (pathname or "").startswith("/admin"):
        return "Hello Admin, Ready to Get Started?"
    return "Hello, Ready to Get Started?"


# =========================
#   ROUTING (VISIBILITY)
#   - SPA (no refresh)
#   - user login: /login
#   - admin login: /admin/login
# =========================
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

    # If logged in -> show correct container regardless of URL
    if token:
        if role == "admin":
            return show, hide, hide, hide
        return hide, hide, hide, show

    # Not logged in -> show signup only on signup URLs
    if pathname in ("/signup", "/admin/signup"):
        return hide, hide, show, hide

    # Otherwise -> login page (covers /login and /admin/login and anything else)
    return hide, show, hide, hide


# =========================
#   AUTH
#   - login POST /auth/login
#   - signup POST /auth/signup
#   - redirect by updating url.pathname (SPA)
# =========================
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

        # IMPORTANT: admin must use /admin/login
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

        # After signup -> go to the right login page
        target_login = "/admin/login" if inferred_role == "admin" else "/login"
        return None, None, None, "", target_login

    except Exception as e:
        return dash.no_update, dash.no_update, dash.no_update, f"Signup error: {e}", dash.no_update


@callback(
    Output("auth-token", "data", allow_duplicate=True),
    Output("auth-username", "data", allow_duplicate=True),
    Output("auth-role", "data", allow_duplicate=True),
    Output("url", "pathname", allow_duplicate=True),
    Input("logout-btn", "n_clicks"),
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


DEFAULT_MAP_CENTER = (36.8065, 10.1815)

@callback(
    Output("user-map", "figure"),
    Output("user-cameras-store", "data"),
    Input("user-map-interval", "n_intervals"),
    Input("user-path-store", "data"),
    Input("user-map-center", "data"),
    Input("user-map-zoom", "data"),
    Input("url", "pathname"),
)
def update_user_map(n_intervals, path_data, center_store, zoom_store, pathname):
    if not (pathname or "").startswith("/user"):
        return dash.no_update, dash.no_update

    cameras = []
    edges = []

    try:
        cameras_resp = requests.get(f"{API_INTERNAL_URL}/cameras/", timeout=3)
        cameras_resp.raise_for_status()
        cameras = cameras_resp.json() or []
    except Exception:
        cameras = []

    try:
        edges_resp = requests.get(f"{API_INTERNAL_URL}/map/edges", timeout=3)
        edges_resp.raise_for_status()
        edges = edges_resp.json() or []
    except Exception:
        edges = []

    fig = go.Figure()

    # -------- edges (lines) --------
    edge_lats, edge_lons = [], []
    for e in edges:
        if e.get("from_lat") is None or e.get("from_lon") is None:
            continue
        if e.get("to_lat") is None or e.get("to_lon") is None:
            continue
        edge_lats.extend([e["from_lat"], e["to_lat"], None])
        edge_lons.extend([e["from_lon"], e["to_lon"], None])

    if edge_lats:
        fig.add_trace(
            go.Scattermapbox(
                lat=edge_lats,
                lon=edge_lons,
                mode="lines",
                line={"width": 2, "color": "#94a3b8"},
                hoverinfo="skip",
                name="Routes",
            )
        )

    # -------- cameras (icons) --------
    cam_lats, cam_lons, cam_text, cam_custom = [], [], [], []
    for cam in cameras:
        lat = cam.get("location_lat")
        lon = cam.get("location_lon")
        if lat is None or lon is None:
            continue
        cam_lats.append(lat)
        cam_lons.append(lon)
        cam_custom.append(cam.get("camera_code"))
        cam_text.append(f"{cam.get('name') or cam.get('camera_code')}")

    if cam_lats:
        fig.add_trace(
            go.Scattermapbox(
                lat=cam_lats,
                lon=cam_lons,
                mode="markers+text",
                marker={"size": 18, "color": "rgba(0,0,0,0)"},
                text=["📷"] * len(cam_lats),
                textfont={"size": 18, "color": "#1d4ed8"},
                textposition="middle center",
                hovertext=cam_text,
                customdata=cam_custom,
                hovertemplate="<b>%{hovertext}</b><extra></extra>",
                name="Cameras",
            )
        )

    # -------- path overlay --------
    if path_data and path_data.get("path"):
        path_points = path_data.get("path") or []
        path_lats = [p["latitude"] for p in path_points]
        path_lons = [p["longitude"] for p in path_points]
        if path_lats and path_lons:
            fig.add_trace(
                go.Scattermapbox(
                    lat=path_lats,
                    lon=path_lons,
                    mode="lines+markers",
                    line={"width": 4, "color": "#55AEE1"},
                    marker={"size": 8, "color": "#1d4ed8"},
                    name="Path",
                )
            )

    # -------- center / zoom --------
    zoom = float(zoom_store or 12)

    # si user a fait une recherche -> on utilise center_store
    if isinstance(center_store, dict) and center_store.get("lat") is not None and center_store.get("lon") is not None:
        center_lat = float(center_store["lat"])
        center_lon = float(center_store["lon"])
    else:
        # sinon centre auto (comme avant)
        center_lat, center_lon = DEFAULT_MAP_CENTER
        if cam_lats:
            center_lat = sum(cam_lats) / len(cam_lats)
            center_lon = sum(cam_lons) / len(cam_lons)
        elif edge_lats:
            edge_lats_no_none = [v for v in edge_lats if v is not None]
            edge_lons_no_none = [v for v in edge_lons if v is not None]
            if edge_lats_no_none and edge_lons_no_none:
                center_lat = sum(edge_lats_no_none) / len(edge_lats_no_none)
                center_lon = sum(edge_lons_no_none) / len(edge_lons_no_none)

    # fallback trace si vide
    if not fig.data:
        fig.add_trace(
            go.Scattermapbox(
                lat=[center_lat],
                lon=[center_lon],
                mode="markers",
                marker={"size": 1, "opacity": 0},
                hoverinfo="skip",
                showlegend=False,
                name="Base",
            )
        )

    fig.update_layout(
        mapbox={
            "style": "open-street-map",
            "center": {"lat": center_lat, "lon": center_lon},
            "zoom": zoom,
        },
        margin={"l": 0, "r": 0, "t": 0, "b": 0},
        uirevision="user-map",
        legend={"orientation": "h", "y": 0.01, "x": 0.01},
        showlegend=False,
    )

    return fig, cameras


@callback(
    Output("user-camera-stream", "src"),
    Output("user-camera-info", "children"),
    Input("user-map", "clickData"),
    State("user-cameras-store", "data"),
)
def update_user_camera_panel(click_data, cameras):
    if not click_data or not cameras:
        return dash.no_update, dash.no_update

    point = click_data.get("points", [{}])[0]
    camera_code = point.get("customdata")
    if not camera_code:
        return dash.no_update, dash.no_update

    cam = next((c for c in cameras if c.get("camera_code") == camera_code), None)
    if not cam:
        return dash.no_update, dash.no_update

    stream_url = f"{API_PUBLIC_URL}/cameras/{camera_code}/annotated-stream"
    info = html.Div(
        className="user-camera-metrics",
        children=[
            html.Div(f"Code: {camera_code}"),
            html.Div(f"Route: {cam.get('route_id') or 'N/A'}"),
            html.Div(f"Status: {'Active' if cam.get('is_active') else 'Inactive'}"),
        ],
    )
    return stream_url, info


@callback(
    Output("path-start-node", "options"),
    Output("path-end-node", "options"),
    Input("user-map-interval", "n_intervals"),
)
def load_path_nodes(_):
    options = []
    try:
        resp = requests.get(f"{API_INTERNAL_URL}/map/nodes", timeout=3)
        resp.raise_for_status()
        nodes = resp.json()
        options = [
            {
                "label": f"{n.get('code')} - {n.get('name') or n.get('code')}",
                "value": n.get("id"),
            }
            for n in nodes
        ]
    except Exception:
        options = []
    return options, options


@callback(
    Output("user-path-store", "data"),
    Output("path-result", "children"),
    Input("path-find-btn", "n_clicks"),
    State("path-start-node", "value"),
    State("path-end-node", "value"),
    prevent_initial_call=True,
)
def find_shortest_path(n_clicks, start_id, end_id):
    if not n_clicks:
        return dash.no_update, dash.no_update
    if not start_id or not end_id:
        return dash.no_update, "Please select both start and end nodes."
    if start_id == end_id:
        return dash.no_update, "Start and end nodes must be different."

    try:
        resp = requests.post(
            f"{API_INTERNAL_URL}/map/path",
            json={"start_node_id": start_id, "end_node_id": end_id},
            timeout=5,
        )
        resp.raise_for_status()
        data = resp.json()
    except Exception as e:
        return dash.no_update, f"Path error: {e}"

    if not data.get("path"):
        return data, data.get("message") or "No path found."

    length_m = data.get("total_length_m", 0.0)
    total_cost = data.get("total_cost", 0.0)
    return data, f"Distance: {length_m} m | Cost: {total_cost}"


def handle_logout(n_clicks_admin, n_clicks_user, pathname):
    if not n_clicks_admin and not n_clicks_user:
        return dash.no_update, dash.no_update, dash.no_update, dash.no_update

    # if we are in admin area -> go to admin login, else user login
    target = "/admin/login" if (pathname or "").startswith("/admin") else "/login"
    return None, None, None, target


# =========================
#   AUTH FORM UX
# =========================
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
# =========================================================
# USER MAP (IMPORTANT PART)
# =========================================================

@callback(
    Output("user-map-center", "data", allow_duplicate=True),
    Output("user-map-zoom", "data", allow_duplicate=True),
    Output("user-location-search-error", "children"),
    Output("user-location-search", "value"),
    Input("user-location-search-btn", "n_clicks"),
    State("user-location-search", "value"),
    prevent_initial_call=True,
)
def search_location_on_map(n_clicks, query):
    if not n_clicks:
        return dash.no_update, dash.no_update, dash.no_update, dash.no_update

    if not query or not query.strip():
        return dash.no_update, dash.no_update, "Type a location first.", dash.no_update

    try:
        url = "https://nominatim.openstreetmap.org/search"
        params = {"format": "json", "q": query.strip(), "limit": 1}
        headers = {"User-Agent": "smart-traffic-system/1.0 (dash)"}
        r = requests.get(url, params=params, headers=headers, timeout=10)
        r.raise_for_status()
        data = r.json() or []
        if not data:
            return dash.no_update, dash.no_update, "Location not found.", dash.no_update

        lat = float(data[0]["lat"])
        lon = float(data[0]["lon"])
        return {"lat": lat, "lon": lon}, 14, "", query

    except Exception as e:
        return dash.no_update, dash.no_update, f"Geocoding error: {e}", dash.no_update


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
    Output("selected-camera", "data", allow_duplicate=True),
    Output("selected-camera-title", "children"),
    # Output("selected-camera-stream", "src"),
    # Output("selected-camera-stream", "style"),
    Output("selected-camera-meta", "children"),
    Input("user-map", "clickData"),
    # State("cameras-cache", "data"),
    prevent_initial_call=True,
)
def select_camera_from_map(click_data, cameras_cache):
    if not click_data or "points" not in click_data or not click_data["points"]:
        return dash.no_update, dash.no_update, dash.no_update, dash.no_update, dash.no_update

    point = click_data["points"][0]
    cd = point.get("customdata") or {}
    code = cd.get("camera_code") or ""
    if not code:
        return dash.no_update, "Select a camera", "", {"display": "none"}, "No camera code."

    # find full cam object from cache (optional)
    cam_obj = None
    for c in (cameras_cache or []):
        c_code = c.get("camera_code") or c.get("code")
        if c_code == code:
            cam_obj = c
            break

    name = (cam_obj or {}).get("name") or cd.get("name") or code
    route_id = (cam_obj or {}).get("route_id") or cd.get("route_id") or "N/A"
    is_active = (cam_obj or {}).get("is_active")
    status = "Active" if is_active else "Inactive"
    congestion = (cam_obj or {}).get("congestion_level")
    vehicle_count = (cam_obj or {}).get("vehicle_count")

    meta = f"Route: {route_id} | Status: {status}"
    if congestion is not None:
        meta += f" | Congestion: {congestion}"
    if vehicle_count is not None:
        meta += f" | Vehicles: {vehicle_count}"

    stream_url = f"{API_PUBLIC_URL}/cameras/{code}/annotated-stream"
    return {"camera_code": code}, f"{name} ({code})", stream_url, {"display": "block"}, meta

# =========================
#   HELPERS
# =========================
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
        return float(v)
    except (TypeError, ValueError):
        return None


def safe_int(v):
    if v in (None, "", " "):
        return None
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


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


# =========================
#   ROUTES TABLE + PAGINATION
# =========================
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
                children=[
                    html.Td("No routes found", colSpan=7, style={"textAlign": "center"}),
                ]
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
                        html.Td(r.get("priority") or ""),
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


# =========================
#   CAMERAS GRID
# =========================
@callback(
    Output("cameras-tiles", "children"),
    Input("cameras-interval", "n_intervals"),
    Input("cameras-action-done", "children"),
)
def update_camera_tiles(n_intervals, action_done):
    try:
        resp = requests.get(f"{API_INTERNAL_URL}/cameras/", timeout=3)
        resp.raise_for_status()
        cameras = resp.json()
    except Exception as e:
        return [
            html.Div(
                className="camera-tile",
                children=[
                    html.Div(
                        className="camera-media",
                        children=[
                            html.Div(
                                f"Error loading cameras: {e}",
                                style={
                                    "color": "white",
                                    "padding": "1rem",
                                    "textAlign": "center",
                                },
                            )
                        ],
                    )
                ],
            )
        ]

    route_lookup = {}
    try:
        routes_resp = requests.get(f"{API_INTERNAL_URL}/routes/", timeout=3)
        routes_resp.raise_for_status()
        route_lookup = {r["id"]: (r.get("name") or r["id"]) for r in routes_resp.json()}
    except Exception:
        route_lookup = {}

    tiles = [build_camera_tile(cam, route_lookup) for cam in cameras]
    if not tiles:
        return [
            html.Div(
                className="camera-tile",
                children=[
                    html.Div(
                        className="camera-media",
                        children=[
                            html.Div(
                                "No cameras found.",
                                style={
                                    "color": "white",
                                    "padding": "1rem",
                                    "textAlign": "center",
                                },
                            )
                        ],
                    )
                ],
            )
        ]
    return tiles


# =========================
#   ROUTES MODALS
# =========================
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
    Output("edit-route-priority", "value"),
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
            return "modal-overlay hidden", "", "", "", "", "", ""

        route_id = trig.get("index")
        try:
            resp = requests.get(f"{API_INTERNAL_URL}/routes/{route_id}")
            resp.raise_for_status()
            r = resp.json()
        except Exception:
            return "modal-overlay", route_id, "", "", "", "", ""

        return (
            "modal-overlay",
            r["id"],
            r["name"],
            r.get("length_km") or "",
            r.get("lanes") or "",
            r.get("description") or "",
            r.get("priority") or "",
        )

    return "modal-overlay hidden", "", "", "", "", "", ""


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
    State("add-route-priority", "value"),
    State("edit-route-id", "value"),
    State("edit-route-name", "value"),
    State("edit-route-length", "value"),
    State("edit-route-lanes", "value"),
    State("edit-route-description", "value"),
    State("edit-route-priority", "value"),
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
    add_priority,
    edit_id,
    edit_name,
    edit_length,
    edit_lanes,
    edit_desc,
    edit_priority,
):
    trig = ctx.triggered_id
    triggered_value = ctx.triggered[0]["value"] if ctx.triggered else None

    # ADD
    if trig == "confirm-add-route-modal-btn" and triggered_value:
        if not add_id or not add_name:
            return str(time.time()), dash.no_update, dash.no_update, dash.no_update, dash.no_update, dash.no_update

        payload = {"id": add_id, "name": add_name, "priority": safe_int(add_priority) or 1}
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
            print("Error creating route:", e)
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

        prio_val = safe_int(edit_priority)
        if prio_val is not None:
            payload["priority"] = prio_val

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
                print("Error updating route:", e)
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
    except Exception as e:
        print("Error deleting route:", e)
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


# =========================
#   CAMERAS MODALS + CRUD
# =========================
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
            except Exception as e:
                print("Error updating camera:", e)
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
        print("Error creating camera:", e)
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
    except Exception as e:
        print("Error deleting camera:", e)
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
