import math
import time
import requests

import dash
from dash import html, dcc, ctx
from dash.dependencies import Input, Output, State, ALL

# ---------- CONFIG ----------
API_BASE_URL = "http://127.0.0.1:8000"  # ⬅️ adapte si besoin
PAGE_SIZE = 5  # nb de routes par page

app = dash.Dash(
    __name__,
    suppress_callback_exceptions=True,
)


# ---------- TOP NAVBAR ----------
def build_top_navbar():
    return html.Nav(
        className="top-navbar",
        children=[
            html.Div(
                className="top-navbar__logo-section",
                children=[
                    html.Img(
                        src=app.get_asset_url("icons/logo.png"),
                        className="top-navbar__logo",
                    ),
                    html.H1("Smart Traffic System", className="top-navbar__title"),
                ],
            ),
            html.Div(
                className="top-navbar__actions-section",
                children=[
                    html.Div(
                        className="top-navbar__icons-desktop",
                        children=[
                            html.Button(
                                className="top-navbar__icon-button",
                                title="Settings",
                                children=html.Img(
                                    src=app.get_asset_url("icons/settings.svg"),
                                    className="top-navbar__icon-svg",
                                    alt="Settings",
                                ),
                            ),
                            html.Div(
                                className="alert-bell-container",
                                children=[
                                    html.Div(
                                        className="bell-icon",
                                        children=html.Img(
                                            src=app.get_asset_url("icons/bell.svg"),
                                            className="top-navbar__icon-svg",
                                            alt="Notifications",
                                        ),
                                    ),
                                ],
                            ),
                            html.Div(
                                className="top-navbar__profile-container",
                                children=[
                                    html.Button(
                                        className="top-navbar__icon-button",
                                        title="Profile",
                                        children=html.Img(
                                            src=app.get_asset_url("icons/profile.svg"),
                                            className="top-navbar__icon-svg",
                                            alt="Profile",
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


# ---------- SIDEBAR + TOGGLE ----------
def build_sidebar():
    menu_items = [
        {"label": "Dashboard", "icon": "icons/dashboard.svg"},
        {"label": "Cameras", "icon": "icons/camera.svg"},
        {"label": "Routes", "icon": "icons/routes.svg"},
    ]

    return html.Div(
        className="sidebar-wrapper",
        children=[
            html.Button(
                id="sidebar-toggle",
                className="sidebar-toggle",
                children=html.Img(
                    id="sidebar-toggle-icon",
                    src=app.get_asset_url("icons/Close.svg"),  # ouvert par défaut
                    className="toggle-icon",
                    alt="Menu toggle",
                ),
            ),
            html.Nav(
                id="side-nav",
                className="side-nav active",  # active par défaut
                children=html.Ul(
                    className="menu-list",
                    children=[
                        html.Li(
                            className="menu-item",
                            children=html.A(
                                className="menu-link active" if i == 0 else "menu-link",
                                href="#",
                                children=[
                                    html.Img(
                                        src=app.get_asset_url(item["icon"]),
                                        className="menu-icon",
                                        alt=f"{item['label']} icon",
                                    ),
                                    html.Span(item["label"], className="menu-label"),
                                ],
                            ),
                        )
                        for i, item in enumerate(menu_items)
                    ],
                ),
            ),
        ],
    )


# ---------- CAMERAS PAGE (stream + métriques YOLO en live) ----------
def build_cameras_page():
    return html.Div(
        className="container",
        children=[
            html.Div(
                className="card",
                children=[
                    html.Div(
                        className="header",
                        children=[html.H1("Cameras", className="title")],
                    ),
                    # rafraîchit les infos cameras toutes les 2 secondes
                    dcc.Interval(
                        id="cameras-interval",
                        interval=2 * 1000,
                        n_intervals=0,
                    ),
                    html.Div(
                        id="cameras-list",
                        className="camera-list",
                        children=[html.P("Loading cameras...")],
                    ),
                ],
            )
        ],
    )


# ---------- ROUTES PAGE (table + modals + pagination) ----------
def build_routes_page():
    return html.Div(
        className="container",
        children=[
            html.Div(
                className="card",
                children=[
                    # ---------- HEADER ----------
                    html.Div(
                        className="header",
                        children=[
                            html.H1("Routes Management", className="title"),
                            html.Div(
                                className="btn-right",
                                children=[
                                    # Search
                                    html.Div(
                                        className="autocomplete-container",
                                        children=[
                                            html.Div(
                                                className="top-navbar__search-container",
                                                children=[
                                                    dcc.Input(
                                                        id="route-search",
                                                        type="search",
                                                        placeholder="Search by id or name",
                                                        className="top-navbar__search-input",
                                                    ),
                                                ],
                                            ),
                                        ],
                                    ),
                                    # Add Route button
                                    html.Button(
                                        id="open-add-route-modal-btn",
                                        className="add-btn",
                                        children=[
                                            html.Span(
                                                style={
                                                    "paddingRight": "6px",
                                                    "paddingTop": "3%",
                                                },
                                                children=html.Img(
                                                    src=app.get_asset_url(
                                                        "icons/add-user.svg"
                                                    ),
                                                    style={
                                                        "width": "24px",
                                                        "height": "24px",
                                                    },
                                                    alt="Add route",
                                                ),
                                            ),
                                            "Add Route",
                                        ],
                                    ),
                                ],
                            ),
                        ],
                    ),
                    # ---------- TABLE ----------
                    html.Div(
                        className="table-container",
                        children=[
                            html.Table(
                                className="table",
                                children=[
                                    html.Thead(
                                        html.Tr(
                                            children=[
                                                html.Th("Route ID"),
                                                html.Th("Name"),
                                                html.Th("Length (km)"),
                                                html.Th("Lanes"),
                                                html.Th("Priority"),
                                                html.Th("Description"),
                                                html.Th("Actions"),
                                            ]
                                        )
                                    ),
                                    html.Tbody(
                                        id="routes-table-body",
                                        children=[],
                                    ),
                                ],
                            )
                        ],
                    ),
                    # ---------- PAGINATION ----------
                    html.Div(
                        id="routes-pagination-wrapper",
                        className="d-flex justify-content-center mt-4",
                        children=[],
                    ),
                ],
            ),

            # ---------- ADD ROUTE MODAL ----------
            html.Div(
                id="add-route-modal",
                className="modal-overlay hidden",
                children=[
                    html.Div(
                        className="modal",
                        children=[
                            html.Div(
                                className="modal-header",
                                children=[
                                    html.H2("Add New Route", className="modal-title"),
                                    html.Button(
                                        id="close-add-route-modal-btn",
                                        className="close-btn",
                                        children="×",
                                        type="button",
                                    ),
                                ],
                            ),
                            html.Form(
                                children=[
                                    # ID
                                    html.Div(
                                        className="form-group",
                                        children=[
                                            dcc.Input(
                                                id="add-route-id",
                                                type="text",
                                                placeholder=" ",
                                            ),
                                            html.Label(
                                                "Route ID (ex: R1)",
                                                htmlFor="add-route-id",
                                            ),
                                        ],
                                    ),
                                    # Name
                                    html.Div(
                                        className="form-group",
                                        children=[
                                            dcc.Input(
                                                id="add-route-name",
                                                type="text",
                                                placeholder=" ",
                                            ),
                                            html.Label(
                                                "Name", htmlFor="add-route-name"),
                                        ],
                                    ),
                                    # Length
                                    html.Div(
                                        className="form-group",
                                        children=[
                                            dcc.Input(
                                                id="add-route-length",
                                                type="number",
                                                placeholder=" ",
                                            ),
                                            html.Label(
                                                "Length (km)",
                                                htmlFor="add-route-length",
                                            ),
                                        ],
                                    ),
                                    # Lanes
                                    html.Div(
                                        className="form-group",
                                        children=[
                                            dcc.Input(
                                                id="add-route-lanes",
                                                type="number",
                                                placeholder=" ",
                                            ),
                                            html.Label(
                                                "Lanes", htmlFor="add-route-lanes"),
                                        ],
                                    ),
                                    # Priority
                                    html.Div(
                                        className="form-group",
                                        children=[
                                            dcc.Input(
                                                id="add-route-priority",
                                                type="number",
                                                placeholder=" ",
                                            ),
                                            html.Label(
                                                "Priority",
                                                htmlFor="add-route-priority",
                                            ),
                                        ],
                                    ),
                                    # Description
                                    html.Div(
                                        className="form-group",
                                        children=[
                                            dcc.Input(
                                                id="add-route-description",
                                                type="text",
                                                placeholder=" ",
                                            ),
                                            html.Label(
                                                "Description",
                                                htmlFor="add-route-description",
                                            ),
                                        ],
                                    ),
                                    html.Div(
                                        className="form-footer",
                                        children=[
                                            html.Button(
                                                id="confirm-add-route-modal-btn",
                                                type="button",
                                                className="btn-btn btn-btn-primary",
                                                children="Add Route",
                                            ),
                                            html.Button(
                                                id="cancel-add-route-modal-btn",
                                                type="button",
                                                className="btn-btn btn-btn-secondary",
                                                children="Cancel",
                                            ),
                                        ],
                                    ),
                                ]
                            ),
                        ],
                    )
                ],
            ),

            # ---------- EDIT ROUTE MODAL ----------
            html.Div(
                id="edit-route-modal",
                className="modal-overlay hidden",
                children=[
                    html.Div(
                        className="modal",
                        children=[
                            html.Div(
                                className="modal-header",
                                children=[
                                    html.H2("Edit Route", className="modal-title"),
                                    html.Button(
                                        id="close-edit-route-modal-btn",
                                        className="close-btn",
                                        children="×",
                                        type="button",
                                    ),
                                ],
                            ),
                            html.Form(
                                children=[
                                    # ID (read-only)
                                    html.Div(
                                        className="form-group",
                                        children=[
                                            dcc.Input(
                                                id="edit-route-id",
                                                type="text",
                                                placeholder=" ",
                                                readOnly=True,
                                            ),
                                            html.Label(
                                                "Route ID", htmlFor="edit-route-id"
                                            ),
                                        ],
                                    ),
                                    # Name
                                    html.Div(
                                        className="form-group",
                                        children=[
                                            dcc.Input(
                                                id="edit-route-name",
                                                type="text",
                                                placeholder=" ",
                                            ),
                                            html.Label(
                                                "Name", htmlFor="edit-route-name"),
                                        ],
                                    ),
                                    # Length
                                    html.Div(
                                        className="form-group",
                                        children=[
                                            dcc.Input(
                                                id="edit-route-length",
                                                type="number",
                                                placeholder=" ",
                                            ),
                                            html.Label(
                                                "Length (km)",
                                                htmlFor="edit-route-length",
                                            ),
                                        ],
                                    ),
                                    # Lanes
                                    html.Div(
                                        className="form-group",
                                        children=[
                                            dcc.Input(
                                                id="edit-route-lanes",
                                                type="number",
                                                placeholder=" ",
                                            ),
                                            html.Label(
                                                "Lanes", htmlFor="edit-route-lanes"),
                                        ],
                                    ),
                                    # Priority
                                    html.Div(
                                        className="form-group",
                                        children=[
                                            dcc.Input(
                                                id="edit-route-priority",
                                                type="number",
                                                placeholder=" ",
                                            ),
                                            html.Label(
                                                "Priority",
                                                htmlFor="edit-route-priority",
                                            ),
                                        ],
                                    ),
                                    # Description
                                    html.Div(
                                        className="form-group",
                                        children=[
                                            dcc.Input(
                                                id="edit-route-description",
                                                type="text",
                                                placeholder=" ",
                                            ),
                                            html.Label(
                                                "Description",
                                                htmlFor="edit-route-description",
                                            ),
                                        ],
                                    ),
                                    html.Div(
                                        className="form-footer",
                                        children=[
                                            html.Button(
                                                id="confirm-edit-route-modal-btn",
                                                type="button",
                                                className="btn-btn btn-btn-primary",
                                                children="Save Changes",
                                            ),
                                            html.Button(
                                                id="cancel-edit-route-modal-btn",
                                                type="button",
                                                className="btn-btn btn-btn-secondary",
                                                children="Cancel",
                                            ),
                                        ],
                                    ),
                                ]
                            ),
                        ],
                    )
                ],
            ),
        ],
    )


# ---------- LAYOUT GLOBAL ----------
app.layout = html.Div(
    className="app-root",
    children=[
        dcc.Store(id="current-page", data=1),
        html.Div(id="routes-action-done", style={"display": "none"}),
        build_top_navbar(),
        html.Div(
            id="app-shell",
            className="app-shell sidebar-open",
            children=[
                build_sidebar(),
                html.Main(
                    id="app-content",
                    className="app-content",
                    children=[
                        build_routes_page(),
                        html.Hr(),
                        build_cameras_page(),  # 🔥 section cameras
                    ],
                ),
            ],
        ),
    ],
)


# ---------- CALLBACK : TOGGLE SIDEBAR ----------
@app.callback(
    Output("side-nav", "className"),
    Output("sidebar-toggle-icon", "src"),
    Output("app-shell", "className"),
    Input("sidebar-toggle", "n_clicks"),
)
def toggle_sidebar(n_clicks):
    if not n_clicks or n_clicks % 2 == 0:
        sidebar_class = "side-nav active"
        icon_src = app.get_asset_url("icons/Close.svg")
        shell_class = "app-shell sidebar-open"
    else:
        sidebar_class = "side-nav"
        icon_src = app.get_asset_url("icons/Menu.svg")
        shell_class = "app-shell"
    return sidebar_class, icon_src, shell_class


# ---------- HELPERS ----------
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


# ---------- CALLBACK CAMERAS : rafraîchir les cartes ----------
@app.callback(
    Output("cameras-list", "children"),
    Input("cameras-interval", "n_intervals"),
)
def update_cameras_list(n_intervals):
    try:
        resp = requests.get(f"{API_BASE_URL}/cameras/")
        resp.raise_for_status()
        cameras = resp.json()
    except Exception as e:
        return [
            html.P(
                f"Error loading cameras from backend: {e}",
                style={"color": "red"},
            )
        ]

    if not cameras:
        return [html.P("No cameras configured yet.")]

    cards = []
    for cam in cameras:
        camera_code = cam.get("camera_code") or cam.get("name")
        if not camera_code:
            continue

        # URL de stream (ton endpoint FastAPI)
        video_src = f"{API_BASE_URL}/cameras/{camera_code}/stream"

        cards.append(
            html.Div(
                className="camera-card",
                children=[
                    html.Video(
                        src=video_src,
                        controls=True,
                        muted=True,
                        autoPlay=True,
                        width="400",
                    ),
                    html.Div(
                        className="camera-info",
                        children=[
                            html.P(f"Name: {cam.get('name', '')}"),
                            html.P(f"Code: {camera_code}"),
                            html.P(f"Route: {cam.get('route_id', '')}"),
                            html.P(f"Source type: {cam.get('source_type', '')}"),
                            html.P(
                                f"Congestion Level: {cam.get('congestion_level', 'N/A')}"
                            ),
                            html.P(
                                f"Vehicle Count: {cam.get('vehicle_count', 'N/A')}"
                            ),
                            html.P(
                                f"Avg Speed: {cam.get('avg_speed_kmh', 'N/A')} km/h"
                            ),
                        ],
                    ),
                ],
            )
        )

    return cards


# ---------- CALLBACK : TABLE + PAGINATION (Routes) ----------
@app.callback(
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
        resp = requests.get(f"{API_BASE_URL}/routes/")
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
                    html.Td(
                        "No routes found",
                        colSpan=7,
                        style={"textAlign": "center"},
                    ),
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
                                        id={
                                            "type": "open-edit-route-modal-btn",
                                            "index": r["id"],
                                        },
                                        className="btn-action btn-edit",
                                        title="Edit route",
                                        children=html.Img(
                                            src=app.get_asset_url("icons/edit.svg"),
                                            alt="Edit",
                                            style={
                                                "width": "16px",
                                                "height": "16px",
                                            },
                                        ),
                                    ),
                                    html.Button(
                                        id={
                                            "type": "delete-route-btn",
                                            "index": r["id"],
                                        },
                                        className="btn-action btn-delete",
                                        title="Delete route",
                                        children=html.Img(
                                            src=app.get_asset_url("icons/delete.svg"),
                                            alt="Delete",
                                            style={
                                                "width": "16px",
                                                "height": "16px",
                                            },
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
                            className="page-item disabled"
                            if new_page == 1
                            else "page-item",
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
                            className="page-item disabled"
                            if new_page == total_pages
                            else "page-item",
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


# ---------- CALLBACK : ADD ROUTE MODAL OPEN/CLOSE ----------
@app.callback(
    Output("add-route-modal", "className"),
    Input("open-add-route-modal-btn", "n_clicks"),
    Input("close-add-route-modal-btn", "n_clicks"),
    Input("cancel-add-route-modal-btn", "n_clicks"),
    Input("confirm-add-route-modal-btn", "n_clicks"),
    prevent_initial_call=True,
)
def toggle_add_route_modal(open_n, close_n, cancel_n, confirm_n):
    trig = ctx.triggered_id

    if trig == "open-add-route-modal-btn":
        return "modal-overlay"

    return "modal-overlay hidden"


# ---------- CALLBACK : EDIT ROUTE MODAL OPEN/CLOSE + PREFILL ----------
@app.callback(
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
            resp = requests.get(f"{API_BASE_URL}/routes/{route_id}")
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


# ---------- CALLBACK : ADD / EDIT / DELETE ROUTE (backend) ----------
@app.callback(
    Output("routes-action-done", "children"),
    Input("confirm-add-route-modal-btn", "n_clicks"),
    Input("confirm-edit-route-modal-btn", "n_clicks"),
    Input({"type": "delete-route-btn", "index": ALL}, "n_clicks"),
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
    delete_clicks,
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
            return str(time.time())

        payload = {
            "id": add_id,
            "name": add_name,
            "priority": safe_int(add_priority) or 1,
        }
        length_val = safe_float(add_length)
        lanes_val = safe_int(add_lanes)
        if length_val is not None:
            payload["length_km"] = length_val
        if lanes_val is not None:
            payload["lanes"] = lanes_val
        if add_desc not in (None, "", " "):
            payload["description"] = add_desc

        try:
            requests.post(f"{API_BASE_URL}/routes/", json=payload)
        except Exception as e:
            print("Error creating route:", e)

        return str(time.time())

    # EDIT
    if trig == "confirm-edit-route-modal-btn" and triggered_value:
        if not edit_id:
            return str(time.time())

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
            try:
                requests.put(f"{API_BASE_URL}/routes/{edit_id}", json=payload)
            except Exception as e:
                print("Error updating route:", e)

        return str(time.time())

    # DELETE
    if isinstance(trig, dict) and trig.get("type") == "delete-route-btn" and triggered_value:
        route_id = trig.get("index")
        try:
            requests.delete(f"{API_BASE_URL}/routes/{route_id}")
        except Exception as e:
            print("Error deleting route:", e)

        return str(time.time())

    return dash.no_update


if __name__ == "__main__":
    app.run(debug=True, port=8050)
