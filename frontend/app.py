import math
import time
import requests
import os
import re

import dash
from dash import html, dcc, ctx
from dash.dependencies import Input, Output, State, ALL
from flask import redirect

# ---------- CONFIG ----------
API_PUBLIC_URL = os.getenv("API_PUBLIC_URL", "http://localhost:8000")
API_INTERNAL_URL = os.getenv("API_INTERNAL_URL", API_PUBLIC_URL)
API_AUTH_URL = os.getenv("API_AUTH_URL", API_PUBLIC_URL)
PAGE_SIZE = 5

app = dash.Dash(
    __name__,
    suppress_callback_exceptions=True,
)

server = app.server


@server.route("/")
def _root_redirect():
    return redirect("/login")


# ---------- TOP NAVBAR ----------
def build_top_navbar(logout_id="logout-btn"):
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
                                id=logout_id,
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
    return html.Div(
        className="sidebar-wrapper",
        children=[
            html.Button(
                id="sidebar-toggle",
                className="sidebar-toggle",
                children=html.Img(
                    id="sidebar-toggle-icon",
                    src=app.get_asset_url("icons/Close.svg"),
                    className="toggle-icon",
                    alt="Menu toggle",
                ),
            ),
            html.Nav(
                id="side-nav",
                className="side-nav active",
                children=html.Ul(
                    className="menu-list",
                    children=[
                        html.Li(
                            className="menu-item",
                            children=dcc.Link(
                                id="nav-routes",
                                className="menu-link",
                                href="/admin/routes",
                                children=[
                                    html.Img(
                                        id="ico-routes",
                                        src=app.get_asset_url("icons/route.svg"),
                                        className="nav-ico",
                                        alt="Routes icon",
                                    ),
                                    html.Span("Routes", className="menu-label"),
                                ],
                            ),
                        ),
                        html.Li(
                            className="menu-item",
                            children=dcc.Link(
                                id="nav-cameras",
                                className="menu-link",
                                href="/admin/cameras",
                                children=[
                                    html.Img(
                                        id="ico-cameras",
                                        src=app.get_asset_url("icons/camera.svg"),
                                        className="nav-ico",
                                        alt="Cameras icon",
                                    ),
                                    html.Span("Cameras", className="menu-label"),
                                ],
                            ),
                        ),
                    ],
                ),
            ),
        ],
    )


def build_user_sidebar():
    return html.Div(
        className="sidebar-wrapper",
        children=[
            html.Button(
                id="user-sidebar-toggle",
                className="sidebar-toggle",
                children=html.Img(
                    id="user-sidebar-toggle-icon",
                    src=app.get_asset_url("icons/Close.svg"),
                    className="toggle-icon",
                    alt="Menu toggle",
                ),
            ),
            html.Nav(
                id="user-side-nav",
                className="side-nav active",
                children=html.Ul(
                    className="menu-list",
                    children=[
                        html.Li(
                            className="menu-item",
                            children=dcc.Link(
                                id="nav-user-home",
                                className="menu-link",
                                href="/user",
                                children=[
                                    html.Img(
                                        id="ico-user-home",
                                        src=app.get_asset_url("icons/route.svg"),
                                        className="nav-ico",
                                        alt="Home icon",
                                    ),
                                    html.Span("Home", className="menu-label"),
                                ],
                            ),
                        ),
                    ],
                ),
            ),
        ],
    )


# ---------- AUTH PAGES ----------
def build_login_page():
    return html.Div(
        className="auth-page",
        children=[
            html.Div(
                className="container",
                children=[
                    html.Div(
                        className="login-card",
                        children=[
                            html.Div(
                                className="logo-container",
                                children=html.Img(
                                    src=app.get_asset_url("icons/logo.png"),
                                    width="120",
                                    height="120",
                                    alt="Logo",
                                ),
                            ),
                            html.H1("Nice to see you again"),
                            html.Div(
                                className="login-form",
                                children=[
                                    html.Div(
                                        className="form-group",
                                        children=[
                                            dcc.Input(
                                                id="login-email",
                                                type="email",
                                                placeholder=" ",
                                            ),
                                            html.Label("Email", htmlFor="login-email"),
                                        ],
                                    ),
                                    html.Div(
                                        className="form-group",
                                        children=[
                                            html.Div(
                                                className="password-input",
                                                children=[
                                                    dcc.Input(
                                                        id="login-password",
                                                        type="password",
                                                        placeholder=" ",
                                                    ),
                                                    html.Label("Password", htmlFor="login-password"),
                                                    html.Button(
                                                        html.I(className="eye-icon"),
                                                        id="login-toggle-password",
                                                        type="button",
                                                        className="toggle-password",
                                                    ),
                                                ],
                                            )
                                        ],
                                    ),
                                    html.Div(
                                        className="form-options",
                                        children=[
                                            html.A(
                                                "Forgot password?",
                                                className="forgot-password",
                                                href="#",
                                            ),
                                        ],
                                    ),
                                    html.Span(id="login-error", className="errorMsg"),
                                    html.Button(
                                        "Sign in",
                                        id="login-submit",
                                        className="login-button",
                                        type="button",
                                    ),
                                ],
                            ),
                            html.Div(
                                style={
                                    "position": "relative",
                                    "marginTop": "1.5rem",
                                    "marginBottom": "1.5rem",
                                    "display": "flex",
                                    "alignItems": "center",
                                    "justifyContent": "center",
                                },
                                children=[
                                    html.Div(
                                        style={
                                            "position": "absolute",
                                            "top": 0,
                                            "right": 0,
                                            "bottom": 0,
                                            "left": 0,
                                            "display": "flex",
                                            "alignItems": "center",
                                        },
                                        children=html.Div(
                                            style={
                                                "width": "100%",
                                                "borderTop": "1px solid rgb(229 231 235)",
                                            }
                                        ),
                                    ),
                                    html.Div(
                                        "or",
                                        style={
                                            "position": "relative",
                                            "paddingLeft": "1rem",
                                            "paddingRight": "1rem",
                                            "fontSize": "0.75rem",
                                            "lineHeight": "1rem",
                                            "color": "rgb(107 114 128)",
                                            "backgroundColor": "rgb(255 255 255)",
                                        },
                                    ),
                                ],
                            ),
                            html.P(
                                className="signup-text",
                                children=[
                                    "Don't have an account? ",
                                    dcc.Link("Sign up now", href="/signup"),
                                ],
                            ),
                        ],
                    )
                ],
            )
        ],
    )


def build_signup_page():
    return html.Div(
        className="auth-page",
        children=[
            html.Div(
                className="container",
                children=[
                    html.Div(
                        className="login-card",
                        children=[
                            html.Div(
                                className="logo-container",
                                children=html.Img(
                                    src=app.get_asset_url("icons/logo.png"),
                                    width="120",
                                    height="120",
                                    alt="Logo",
                                ),
                            ),
                            html.H1(id="signup-title"),
                            html.Div(
                                className="login-form",
                                children=[
                                    html.Div(
                                        className="form-group",
                                        children=[
                                            dcc.Input(
                                                id="signup-email",
                                                type="email",
                                                placeholder="  ",
                                            ),
                                            html.Label("Email", htmlFor="signup-email"),
                                        ],
                                    ),
                                    html.Span(id="signup-email-error", className="errorMsg"),
                                    html.Div(
                                        className="form-group",
                                        children=[
                                            dcc.Input(
                                                id="signup-username",
                                                type="text",
                                                placeholder="  ",
                                            ),
                                            html.Label("User Name", htmlFor="signup-username"),
                                        ],
                                    ),
                                    html.Div(
                                        className="form-group",
                                        children=[
                                            html.Div(
                                                className="password-input",
                                                children=[
                                                    dcc.Input(
                                                        id="signup-password",
                                                        type="password",
                                                        placeholder=" ",
                                                    ),
                                                    html.Label("Password", htmlFor="signup-password"),
                                                    html.Button(
                                                        html.I(className="eye-icon"),
                                                        id="signup-toggle-password",
                                                        type="button",
                                                        className="toggle-password",
                                                    ),
                                                ],
                                            )
                                        ],
                                    ),
                                    html.Div(
                                        className="form-group",
                                        children=[
                                            html.Div(
                                                className="password-input",
                                                children=[
                                                    dcc.Input(
                                                        id="signup-confirm-password",
                                                        type="password",
                                                        placeholder=" ",
                                                    ),
                                                    html.Label("Confirm Password", htmlFor="signup-confirm-password"),
                                                    html.Button(
                                                        html.I(className="eye-icon"),
                                                        id="signup-toggle-confirm",
                                                        type="button",
                                                        className="toggle-password",
                                                    ),
                                                ],
                                            )
                                        ],
                                    ),
                                    html.Span(id="signup-confirm-msg", className="errorMsg"),
                                    html.Span(id="signup-error", className="errorMsg"),
                                    dcc.Interval(
                                        id="signup-msg-interval",
                                        interval=2500,
                                        n_intervals=0,
                                        disabled=True,
                                    ),
                                    html.Button(
                                        "Sign up",
                                        id="signup-submit",
                                        className="login-button",
                                        type="button",
                                    ),
                                ],
                            ),
                            html.Div(
                                style={
                                    "position": "relative",
                                    "marginTop": "1.5rem",
                                    "marginBottom": "1.5rem",
                                    "display": "flex",
                                    "alignItems": "center",
                                    "justifyContent": "center",
                                },
                                children=[
                                    html.Div(
                                        style={
                                            "position": "absolute",
                                            "top": 0,
                                            "right": 0,
                                            "bottom": 0,
                                            "left": 0,
                                            "display": "flex",
                                            "alignItems": "center",
                                        },
                                        children=html.Div(
                                            style={
                                                "width": "100%",
                                                "borderTop": "1px solid rgb(229 231 235)",
                                            }
                                        ),
                                    ),
                                    html.Div(
                                        "or",
                                        style={
                                            "position": "relative",
                                            "paddingLeft": "1rem",
                                            "paddingRight": "1rem",
                                            "fontSize": "0.75rem",
                                            "lineHeight": "1rem",
                                            "color": "rgb(107 114 128)",
                                            "backgroundColor": "rgb(255 255 255)",
                                        },
                                    ),
                                ],
                            ),
                            html.P(
                                className="signup-text",
                                children=[
                                    "Already have an account? ",
                                    dcc.Link("Sign in now", href="/login"),
                                ],
                            ),
                        ],
                    )
                ],
            )
        ],
    )


def build_user_page():
    return html.Div(
        className="user-page",
        children=[
            html.Div(
                className="user-card",
                children=[
                    html.H2(id="user-welcome", className="user-title"),
                    html.P("Interface utilisateur globale (à compléter).", className="user-subtitle"),
                ],
            )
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
                        children=[html.H1("Cameras Management", className="title")],
                    ),
                    dcc.Interval(id="cameras-interval", interval=10 * 1000, n_intervals=0),
                    html.Div(
                        className="camera-grid",
                        children=[
                            html.Div(
                                id="cameras-tiles",
                                className="camera-grid-inner",
                            ),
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
                            ),
                        ],
                    ),
                ],
            )
        ],
    )


def build_add_camera_modal():
    return html.Div(
        id="add-camera-modal",
        className="modal-overlay hidden",
        children=[
            html.Div(
                className="modal",
                children=[
                    html.Div(
                        className="modal-header",
                        children=[
                            html.H2("Add New Camera", className="modal-title"),
                            html.Button(
                                "×",
                                id="close-add-camera-modal-btn",
                                className="close-btn",
                                type="button",
                            ),
                        ],
                    ),
                    html.Div(
                        className="form-group",
                        children=[
                            dcc.Input(id="add-camera-code", type="text", placeholder=" "),
                            html.Label("Camera Code (ex: cam1)", htmlFor="add-camera-code"),
                        ],
                    ),
                    html.Div(
                        className="form-group",
                        children=[
                            dcc.Input(id="add-camera-name", type="text", placeholder=" "),
                            html.Label("Camera Name", htmlFor="add-camera-name"),
                        ],
                    ),
                    html.Div(
                        className="form-group",
                        children=[
                            dcc.Input(id="add-camera-route-id", type="text", placeholder=" "),
                            html.Label("Route ID (ex: R1)", htmlFor="add-camera-route-id"),
                        ],
                    ),
                    html.Div(
                        className="form-group form-group-select",
                        children=[
                            dcc.Dropdown(
                                id="add-camera-source-type",
                                className="form-dd",
                                options=[
                                    {"label": "local", "value": "local"},
                                    {"label": "rtsp", "value": "rtsp"},
                                    {"label": "http", "value": "http"},
                                ],
                                placeholder=" ",
                                value=None,
                                clearable=False,
                                searchable=False,
                            ),
                            html.Label("Source Type", htmlFor="add-camera-source-type"),
                        ],
                    ),
                    html.Div(
                        className="form-group",
                        children=[
                            dcc.Input(id="add-camera-source-url", type="text", placeholder=" "),
                            html.Label("Source URL (ex: cam1_day.mp4)", htmlFor="add-camera-source-url"),
                        ],
                    ),
                    html.Div(
                        className="form-group form-group-select",
                        children=[
                            dcc.Dropdown(
                                id="add-camera-active",
                                className="form-dd",
                                options=[
                                    {"label": "Active", "value": True},
                                    {"label": "Inactive", "value": False},
                                ],
                                placeholder=" ",
                                value=None,
                                clearable=False,
                                searchable=False,
                            ),
                            html.Label("Active", htmlFor="add-camera-active"),
                        ],
                    ),
                    html.Div(
                        className="form-footer",
                        children=[
                            html.Button(
                                "Add Camera",
                                id="confirm-add-camera-modal-btn",
                                className="btn-btn btn-btn-primary",
                                type="button",
                            ),
                            html.Button(
                                "Cancel",
                                id="cancel-add-camera-modal-btn",
                                className="btn-btn btn-btn-secondary",
                                type="button",
                            ),
                        ],
                    ),
                ],
            )
        ],
    )


def build_edit_camera_modal():
    return html.Div(
        id="edit-camera-modal",
        className="modal-overlay hidden",
        children=[
            html.Div(
                className="modal",
                children=[
                    html.Div(
                        className="modal-header",
                        children=[
                            html.H2("Edit Camera", className="modal-title"),
                            html.Button(
                                "×",
                                id="close-edit-camera-modal-btn",
                                className="close-btn",
                                type="button",
                            ),
                        ],
                    ),
                    html.Div(
                        className="form-group",
                        children=[
                            dcc.Input(
                                id="edit-camera-code",
                                type="text",
                                placeholder=" ",
                                readOnly=True,
                            ),
                            html.Label("Camera Code", htmlFor="edit-camera-code"),
                        ],
                    ),
                    html.Div(
                        className="form-group",
                        children=[
                            dcc.Input(id="edit-camera-name", type="text", placeholder=" "),
                            html.Label("Camera Name", htmlFor="edit-camera-name"),
                        ],
                    ),
                    html.Div(
                        className="form-group",
                        children=[
                            dcc.Input(id="edit-camera-route-id", type="text", placeholder=" "),
                            html.Label("Route ID (ex: R1)", htmlFor="edit-camera-route-id"),
                        ],
                    ),
                    html.Div(
                        className="form-group form-group-select",
                        children=[
                            dcc.Dropdown(
                                id="edit-camera-source-type",
                                className="form-dd",
                                options=[
                                    {"label": "local", "value": "local"},
                                    {"label": "rtsp", "value": "rtsp"},
                                    {"label": "http", "value": "http"},
                                ],
                                placeholder=" ",
                                value=None,
                                clearable=False,
                                searchable=False,
                            ),
                            html.Label("Source Type", htmlFor="edit-camera-source-type"),
                        ],
                    ),
                    html.Div(
                        className="form-group",
                        children=[
                            dcc.Input(id="edit-camera-source-url", type="text", placeholder=" "),
                            html.Label("Source URL", htmlFor="edit-camera-source-url"),
                        ],
                    ),
                    html.Div(
                        className="form-group form-group-select",
                        children=[
                            dcc.Dropdown(
                                id="edit-camera-active",
                                className="form-dd",
                                options=[
                                    {"label": "Active", "value": True},
                                    {"label": "Inactive", "value": False},
                                ],
                                placeholder=" ",
                                value=None,
                                clearable=False,
                                searchable=False,
                            ),
                            html.Label("Active", htmlFor="edit-camera-active"),
                        ],
                    ),
                    html.Div(
                        className="form-footer",
                        children=[
                            html.Button(
                                "Save Changes",
                                id="confirm-edit-camera-modal-btn",
                                className="btn-btn btn-btn-primary",
                                type="button",
                            ),
                            html.Button(
                                "Cancel",
                                id="cancel-edit-camera-modal-btn",
                                className="btn-btn btn-btn-secondary",
                                type="button",
                            ),
                        ],
                    ),
                ],
            )
        ],
    )


def build_confirm_delete_route_modal():
    return html.Div(
        id="confirm-delete-route-modal",
        className="modal-overlay hidden swal-overlay",
        children=[
            html.Div(
                className="modal swal-modal",
                children=[
                    html.Div(
                        className="swal-icon swal-icon--warning",
                        children=html.Span("!", className="swal-icon__text"),
                    ),
                    html.Div("Are you sure?", className="swal-title"),
                    html.Div(
                        id="confirm-delete-route-subtitle",
                        className="swal-subtitle",
                        children="You won't be able to revert this!",
                    ),
                    html.Div(
                        className="swal-actions",
                        children=[
                            html.Button(
                                "Yes, delete it!",
                                id="confirm-delete-route-modal-btn",
                                className="swal-btn swal-btn--confirm",
                                type="button",
                            ),
                            html.Button(
                                "No, cancel!",
                                id="cancel-delete-route-modal-btn",
                                className="swal-btn swal-btn--cancel",
                                type="button",
                            ),
                        ],
                    ),
                ],
            )
        ],
    )


def build_routes_feedback_modal():
    return html.Div(
        id="routes-feedback-modal",
        className="modal-overlay hidden swal-overlay",
        children=[
            html.Div(
                className="modal swal-modal swal-modal--feedback",
                children=[
                    html.Div(id="routes-feedback-icon", className="swal-icon"),
                    html.Div(
                        id="routes-feedback-message",
                        className="swal-title",
                    ),
                    html.Div(
                        className="swal-actions swal-actions--single",
                        children=[
                            html.Button(
                                "OK",
                                id="ok-routes-feedback-modal-btn",
                                className="swal-btn swal-btn--confirm",
                                type="button",
                            ),
                        ],
                    ),
                ],
            )
        ],
    )


def build_confirm_delete_camera_modal():
    return html.Div(
        id="confirm-delete-camera-modal",
        className="modal-overlay hidden swal-overlay",
        children=[
            html.Div(
                className="modal swal-modal",
                children=[
                    html.Div(
                        className="swal-icon swal-icon--warning",
                        children=html.Span("!", className="swal-icon__text"),
                    ),
                    html.Div("Are you sure?", className="swal-title"),
                    html.Div(
                        id="confirm-delete-camera-subtitle",
                        className="swal-subtitle",
                        children="You won't be able to revert this!",
                    ),
                    html.Div(
                        className="swal-actions",
                        children=[
                            html.Button(
                                "Yes, delete it!",
                                id="confirm-delete-camera-modal-btn",
                                className="swal-btn swal-btn--confirm",
                                type="button",
                            ),
                            html.Button(
                                "No, cancel!",
                                id="cancel-delete-camera-modal-btn",
                                className="swal-btn swal-btn--cancel",
                                type="button",
                            ),
                        ],
                    ),
                ],
            )
        ],
    )


def build_cameras_feedback_modal():
    return html.Div(
        id="cameras-feedback-modal",
        className="modal-overlay hidden swal-overlay",
        children=[
            html.Div(
                className="modal swal-modal swal-modal--feedback",
                children=[
                    html.Div(id="cameras-feedback-icon", className="swal-icon"),
                    html.Div(
                        id="cameras-feedback-message",
                        className="swal-title",
                    ),
                    html.Div(
                        className="swal-actions swal-actions--single",
                        children=[
                            html.Button(
                                "OK",
                                id="ok-cameras-feedback-modal-btn",
                                className="swal-btn swal-btn--confirm",
                                type="button",
                            ),
                        ],
                    ),
                ],
            )
        ],
    )


# ---------- CALLBACK CAMERAS : rafraîchir les tiles (SANS le +) ----------
@app.callback(
    Output("cameras-tiles", "children"),
    Input("cameras-interval", "n_intervals"),
    Input("cameras-action-done", "children"),
)
def update_cameras_list(n_intervals, action_done):
    try:
        resp = requests.get(f"{API_INTERNAL_URL}/cameras/", timeout=2.5)
        resp.raise_for_status()
        cameras = resp.json() or []
    except Exception as e:
        return [html.P(f"Error loading cameras from backend: {e}", style={"color": "red"})]

    routes_by_id = {}
    try:
        rr = requests.get(f"{API_INTERNAL_URL}/routes/", timeout=2.0)
        if rr.status_code == 200:
            routes = rr.json() or []
            routes_by_id = {
                r.get("id"): r.get("name")
                for r in routes
                if isinstance(r, dict) and r.get("id")
            }
    except Exception:
        routes_by_id = {}

    tiles = []

    for cam in cameras:
        camera_code = cam.get("camera_code")
        if not camera_code:
            continue

        annotated_src = f"{API_PUBLIC_URL}/cameras/{camera_code}/annotated-stream?ts={int(time.time())}"

        frame_info = None
        try:
            fr = requests.get(f"{API_INTERNAL_URL}/cameras/{camera_code}/latest-frame", timeout=0.8)
            if fr.status_code == 200:
                frame_info = fr.json()
        except Exception:
            frame_info = None

        hud_vehicle = (frame_info or {}).get("vehicle_count", cam.get("vehicle_count", "N/A"))
        hud_cong = (frame_info or {}).get("congestion_level", cam.get("congestion_level", "N/A"))

        route_id = cam.get("route_id", "")
        route_name = routes_by_id.get(route_id) or cam.get("route_name", "N/A")

        status_label = "Active" if cam.get("is_active") else "Inactive"
        badge_label = "LIVE" if cam.get("is_active") else "INACTIVE"

        tiles.append(
            html.Div(
                className="camera-tile",
                children=[
                    html.Div(
                        className="camera-media",
                        children=[
                            html.Img(
                                key=f"stream-{camera_code}",
                                className="camera-video",
                                src=annotated_src,
                                alt=f"{camera_code} stream",
                            ),

                            html.Div(
                                className="camera-hud",
                                children=[
                                    html.Div(f"Vehicles: {hud_vehicle}", className="hud-line"),
                                    html.Div(f"Congestion: {hud_cong}", className="hud-line"),
                                ],
                            ),

                            html.Div(
                                className="camera-overlay",
                                children=[
                                    html.Div(
                                        className="overlay-top",
                                        children=[
                                            html.Div(
                                                className="overlay-title-wrap",
                                                children=[
                                                    html.Div(cam.get("name", camera_code), className="overlay-title"),
                                                    html.Div(f"Code: {camera_code}", className="overlay-subtitle"),
                                                ],
                                            ),
                                            html.Div(
                                                className="overlay-live",
                                                children=[
                                                    html.Span(className="live-dot"),
                                                    html.Span(badge_label, className="live-text"),
                                                ],
                                            ),
                                        ],
                                    ),
                                    html.Div(
                                        className="overlay-body",
                                        children=[
                                            html.Div(f"Route : {route_name}", className="overlay-item"),
                                            html.Div(f"Status : {status_label}", className="overlay-item"),
                                            html.Div(
                                                className="actions",
                                                children=[
                                                    html.Button(
                                                        id={"type": "open-edit-camera-modal-btn", "index": camera_code},
                                                        className="btn-action btn-edit",
                                                        title="Edit camera",
                                                        children=html.Img(
                                                            src=app.get_asset_url("icons/edit.svg"),
                                                            alt="Edit",
                                                            style={"width": "16px", "height": "16px"},
                                                        ),
                                                    ),
                                                    html.Button(
                                                        id={"type": "delete-camera-btn", "index": camera_code},
                                                        className="btn-action btn-delete",
                                                        title="Delete camera",
                                                        children=html.Img(
                                                            src=app.get_asset_url("icons/delete.svg"),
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
                ],
            )
        )

    return tiles


@app.callback(
    Output("cameras-interval", "disabled"),
    Input("url", "pathname"),
    Input("add-camera-modal", "className"),
    Input("edit-camera-modal", "className"),
    Input("confirm-delete-camera-modal", "className"),
    Input("cameras-feedback-modal", "className"),
)
def control_cameras_interval(
    pathname,
    add_modal_class,
    edit_modal_class,
    confirm_delete_class,
    feedback_class,
):
    on_cameras = pathname == "/admin/cameras"
    add_open = add_modal_class and ("hidden" not in add_modal_class)
    edit_open = edit_modal_class and ("hidden" not in edit_modal_class)
    confirm_open = confirm_delete_class and ("hidden" not in confirm_delete_class)
    feedback_open = feedback_class and ("hidden" not in feedback_class)
    modal_open = add_open or edit_open or confirm_open or feedback_open
    return (not on_cameras) or modal_open


# ---------- ROUTES PAGE (table + modals + pagination) ----------
def build_routes_page():
    return html.Div(
        className="container",
        children=[
            html.Div(
                className="card",
                children=[
                    html.Div(
                        className="header",
                        children=[
                            html.H1("Routes Management", className="title"),
                            html.Div(
                                className="btn-right",
                                children=[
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
                                    html.Button(
                                        id="open-add-route-modal-btn",
                                        className="add-btn",
                                        children=[
                                            html.Span(
                                                style={"paddingRight": "6px", "paddingTop": "3%"},
                                                children=html.Img(
                                                    src=app.get_asset_url("icons/add-user.svg"),
                                                    style={"width": "24px", "height": "24px"},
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
                                    html.Tbody(id="routes-table-body", children=[]),
                                ],
                            )
                        ],
                    ),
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
                                    html.Div(
                                        className="form-group",
                                        children=[
                                            dcc.Input(id="add-route-id", type="text", placeholder=" "),
                                            html.Label("Route ID (ex: R1)", htmlFor="add-route-id"),
                                        ],
                                    ),
                                    html.Div(
                                        className="form-group",
                                        children=[
                                            dcc.Input(id="add-route-name", type="text", placeholder=" "),
                                            html.Label("Name", htmlFor="add-route-name"),
                                        ],
                                    ),
                                    html.Div(
                                        className="form-group",
                                        children=[
                                            dcc.Input(id="add-route-length", type="number", placeholder=" "),
                                            html.Label("Length (km)", htmlFor="add-route-length"),
                                        ],
                                    ),
                                    html.Div(
                                        className="form-group",
                                        children=[
                                            dcc.Input(id="add-route-lanes", type="number", placeholder=" "),
                                            html.Label("Lanes", htmlFor="add-route-lanes"),
                                        ],
                                    ),
                                    html.Div(
                                        className="form-group",
                                        children=[
                                            dcc.Input(id="add-route-priority", type="number", placeholder=" "),
                                            html.Label("Priority", htmlFor="add-route-priority"),
                                        ],
                                    ),
                                    html.Div(
                                        className="form-group",
                                        children=[
                                            dcc.Input(id="add-route-description", type="text", placeholder=" "),
                                            html.Label("Description", htmlFor="add-route-description"),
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
                                    html.Div(
                                        className="form-group",
                                        children=[
                                            dcc.Input(
                                                id="edit-route-id",
                                                type="text",
                                                placeholder=" ",
                                                readOnly=True,
                                            ),
                                            html.Label("Route ID", htmlFor="edit-route-id"),
                                        ],
                                    ),
                                    html.Div(
                                        className="form-group",
                                        children=[
                                            dcc.Input(id="edit-route-name", type="text", placeholder=" "),
                                            html.Label("Name", htmlFor="edit-route-name"),
                                        ],
                                    ),
                                    html.Div(
                                        className="form-group",
                                        children=[
                                            dcc.Input(id="edit-route-length", type="number", placeholder=" "),
                                            html.Label("Length (km)", htmlFor="edit-route-length"),
                                        ],
                                    ),
                                    html.Div(
                                        className="form-group",
                                        children=[
                                            dcc.Input(id="edit-route-lanes", type="number", placeholder=" "),
                                            html.Label("Lanes", htmlFor="edit-route-lanes"),
                                        ],
                                    ),
                                    html.Div(
                                        className="form-group",
                                        children=[
                                            dcc.Input(id="edit-route-priority", type="number", placeholder=" "),
                                            html.Label("Priority", htmlFor="edit-route-priority"),
                                        ],
                                    ),
                                    html.Div(
                                        className="form-group",
                                        children=[
                                            dcc.Input(id="edit-route-description", type="text", placeholder=" "),
                                            html.Label("Description", htmlFor="edit-route-description"),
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
        dcc.Location(id="url", refresh=False),
        dcc.Location(id="post-auth-redirect", refresh=True),
        dcc.Store(id="auth-token", storage_type="local"),
        dcc.Store(id="auth-username", storage_type="local"),
        dcc.Store(id="auth-role", storage_type="local"),
        dcc.Store(id="current-page", data=1),
        dcc.Store(id="signup-msg-timer", data=0),
        dcc.Store(id="pending-delete-route-id"),
        dcc.Store(id="pending-delete-camera-code"),
        dcc.Store(id="routes-feedback-status"),
        dcc.Store(id="cameras-feedback-status"),
        dcc.Interval(id="routes-feedback-autoclose", interval=2500, n_intervals=0, disabled=True),
        dcc.Interval(id="cameras-feedback-autoclose", interval=2500, n_intervals=0, disabled=True),
        html.Div(id="routes-action-done", style={"display": "none"}),
        html.Div(id="cameras-action-done", style={"display": "none"}),
        html.Div(
            id="admin-container",
            children=[
                build_top_navbar("logout-btn"),
                html.Div(
                    id="app-shell",
                    className="app-shell sidebar-open",
                    children=[
                        build_sidebar(),
                        html.Main(
                            id="app-content",
                            className="app-content",
                            children=[
                                html.Div(id="page-routes", children=build_routes_page()),
                                html.Div(
                                    id="page-cameras",
                                    children=build_cameras_page(),
                                    style={"display": "none"},
                                ),
                            ],
                        ),
                    ],
                ),
                build_add_camera_modal(),
                build_edit_camera_modal(),
                build_confirm_delete_route_modal(),
                build_routes_feedback_modal(),
                build_confirm_delete_camera_modal(),
                build_cameras_feedback_modal(),
            ],
        ),
        html.Div(id="page-login", children=build_login_page(), style={"display": "none"}),
        html.Div(id="page-signup", children=build_signup_page(), style={"display": "none"}),
        html.Div(
            id="user-container",
            style={"display": "none"},
            children=[
                build_top_navbar("logout-btn-user"),
                html.Div(
                    id="user-app-shell",
                    className="app-shell sidebar-open",
                    children=[
                        build_user_sidebar(),
                        html.Main(
                            id="user-content",
                            className="app-content",
                            children=[html.Div(id="page-user-home", children=build_user_page())],
                        ),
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


@app.callback(
    Output("user-side-nav", "className"),
    Output("user-sidebar-toggle-icon", "src"),
    Output("user-app-shell", "className"),
    Input("user-sidebar-toggle", "n_clicks"),
)
def toggle_user_sidebar(n_clicks):
    if not n_clicks or n_clicks % 2 == 0:
        sidebar_class = "side-nav active"
        icon_src = app.get_asset_url("icons/Close.svg")
        shell_class = "app-shell sidebar-open"
    else:
        sidebar_class = "side-nav"
        icon_src = app.get_asset_url("icons/Menu.svg")
        shell_class = "app-shell"
    return sidebar_class, icon_src, shell_class


# ---------- SWITCH PAGES (hide/show) ----------
@app.callback(
    Output("page-routes", "style"),
    Output("page-cameras", "style"),
    Input("url", "pathname"),
)
def switch_admin_pages(pathname):
    if pathname == "/admin/cameras":
        return {"display": "none"}, {"display": "block"}
    return {"display": "block"}, {"display": "none"}


# ---------- ACTIVE LINK ----------
@app.callback(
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


@app.callback(
    Output("nav-user-home", "className"),
    Input("url", "pathname"),
)
def set_active_user_link(pathname):
    is_active = pathname in ("/user", "/user/", "/user/home")
    return "menu-link active" if is_active else "menu-link"


@app.callback(
    Output("signup-title", "children"),
    Input("url", "pathname"),
)
def set_signup_title(pathname):
    if (pathname or "").startswith("/admin"):
        return "Hello Admin, Ready to Get Started?"
    return "Hello, Ready to Get Started?"


@app.callback(
    Output("admin-container", "style"),
    Output("page-login", "style"),
    Output("page-signup", "style"),
    Output("user-container", "style"),
    Input("url", "pathname"),
    State("auth-token", "data"),
    State("auth-role", "data"),
)
def route_visibility(pathname, token, role):
    # Default hidden
    hide = {"display": "none"}
    show = {"display": "block"}

    if pathname in (None, "/", "/login"):
        if token and role == "admin":
            return show, hide, hide, hide
        if token:
            return hide, hide, hide, show
        return hide, show, hide, hide

    if pathname in ("/signup", "/admin/signup"):
        return hide, hide, show, hide

    if pathname.startswith("/admin"):
        if token and role == "admin":
            return show, hide, hide, hide
        return hide, show, hide, hide

    if pathname == "/user" or pathname.startswith("/user"):
        if token:
            return hide, hide, hide, show
        return hide, show, hide, hide

    # Fallback to login
    return hide, show, hide, hide


@app.callback(
    Output("auth-token", "data", allow_duplicate=True),
    Output("auth-username", "data", allow_duplicate=True),
    Output("auth-role", "data", allow_duplicate=True),
    Output("login-error", "children"),
    Output("post-auth-redirect", "href", allow_duplicate=True),
    Input("login-submit", "n_clicks"),
    State("login-email", "value"),
    State("login-password", "value"),
    prevent_initial_call=True,
)
def handle_login(n_clicks, email, password):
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
            msg = resp.json().get("detail") if resp.headers.get("content-type", "").startswith("application/json") else resp.text
            return dash.no_update, dash.no_update, dash.no_update, msg, dash.no_update
        data = resp.json()
        token = data["token"]["access_token"]
        role = data["token"].get("role") or data["user"].get("role")
        destination = data.get("destination") or ("/admin/routes" if role == "admin" else "/user")
        return token, data["user"]["username"], role, "", destination
    except Exception as e:
        return dash.no_update, dash.no_update, dash.no_update, f"Login error: {e}", dash.no_update


@app.callback(
    Output("auth-token", "data", allow_duplicate=True),
    Output("auth-username", "data", allow_duplicate=True),
    Output("auth-role", "data", allow_duplicate=True),
    Output("signup-error", "children"),
    Output("post-auth-redirect", "href", allow_duplicate=True),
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
            msg = resp.json().get("detail") if resp.headers.get("content-type", "").startswith("application/json") else resp.text
            return dash.no_update, dash.no_update, dash.no_update, msg, dash.no_update
        data = resp.json()
        token = data["token"]["access_token"]
        return None, None, None, "", "/login"
    except Exception as e:
        return dash.no_update, dash.no_update, dash.no_update, f"Signup error: {e}", dash.no_update


@app.callback(
    Output("post-auth-redirect", "href", allow_duplicate=True),
    Input("url", "pathname"),
    State("auth-token", "data"),
    State("auth-role", "data"),
    prevent_initial_call=True,
)
def redirect_if_already_logged(pathname, token, role):
    if pathname in ("/", "/login", "/signup", "/admin/signup") and token and role:
        return "/admin/routes" if role == "admin" else "/user"
    return dash.no_update


@app.callback(
    Output("user-welcome", "children"),
    Input("auth-username", "data"),
)
def update_user_welcome(username):
    if username:
        return f"Bienvenue {username}"
    return "Bienvenue"


def is_valid_email(value: str) -> bool:
    if not value:
        return False
    pattern = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"
    return re.match(pattern, value.strip()) is not None


@app.callback(
    Output("signup-email-error", "children"),
    Input("signup-email", "value"),
)
def validate_signup_email(value):
    if not value:
        return ""
    if is_valid_email(value):
        return ""
    return "Invalid email format."


@app.callback(
    Output("auth-token", "data", allow_duplicate=True),
    Output("auth-username", "data", allow_duplicate=True),
    Output("auth-role", "data", allow_duplicate=True),
    Output("post-auth-redirect", "href", allow_duplicate=True),
    Input("logout-btn", "n_clicks"),
    Input("logout-btn-user", "n_clicks"),
    prevent_initial_call=True,
)
def handle_logout(n_clicks_admin, n_clicks_user):
    if not n_clicks_admin and not n_clicks_user:
        return dash.no_update, dash.no_update, dash.no_update, dash.no_update
    return None, None, None, "/login"


@app.callback(
    Output("login-password", "type"),
    Output("login-toggle-password", "className"),
    Input("login-toggle-password", "n_clicks"),
)
def toggle_login_password(n_clicks):
    if n_clicks and n_clicks % 2 == 1:
        return "text", "toggle-password show"
    return "password", "toggle-password"


@app.callback(
    Output("signup-password", "type"),
    Output("signup-toggle-password", "className"),
    Input("signup-toggle-password", "n_clicks"),
)
def toggle_signup_password(n_clicks):
    if n_clicks and n_clicks % 2 == 1:
        return "text", "toggle-password show"
    return "password", "toggle-password"


@app.callback(
    Output("signup-confirm-password", "type"),
    Output("signup-toggle-confirm", "className"),
    Input("signup-toggle-confirm", "n_clicks"),
)
def toggle_signup_confirm(n_clicks):
    if n_clicks and n_clicks % 2 == 1:
        return "text", "toggle-password show"
    return "password", "toggle-password"


@app.callback(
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


@app.callback(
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
                                            src=app.get_asset_url("icons/edit.svg"),
                                            alt="Edit",
                                            style={"width": "16px", "height": "16px"},
                                        ),
                                    ),
                                    html.Button(
                                        id={"type": "delete-route-btn", "index": r["id"]},
                                        className="btn-action btn-delete",
                                        title="Delete route",
                                        children=html.Img(
                                            src=app.get_asset_url("icons/delete.svg"),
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
    if trig == "open-add-route-modal-btn" and open_n:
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


# ---------- CALLBACK : ADD / EDIT / DELETE ROUTE (backend) ----------
@app.callback(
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
        try:
            resp = requests.post(f"{API_INTERNAL_URL}/routes/", json=payload, timeout=2)
            ok = 200 <= resp.status_code < 300
        except Exception as e:
            print("Error creating route:", e)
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
        return (
            str(time.time()),
            "modal-overlay swal-overlay swal--error",
            f"Failed to create route {add_id}.",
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
            try:
                resp = requests.put(f"{API_INTERNAL_URL}/routes/{edit_id}", json=payload, timeout=2)
                ok = 200 <= resp.status_code < 300
            except Exception as e:
                print("Error updating route:", e)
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
            return (
                str(time.time()),
                "modal-overlay swal-overlay swal--error",
                f"Failed to update route {edit_id}.",
                "error",
                True,
                0,
            )

        return str(time.time()), dash.no_update, dash.no_update, dash.no_update, dash.no_update, dash.no_update

    return dash.no_update, dash.no_update, dash.no_update, dash.no_update, dash.no_update, dash.no_update


# ---------- CONFIRM DELETE ROUTE (custom modal) ----------
@app.callback(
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


@app.callback(
    Output("confirm-delete-route-modal", "className", allow_duplicate=True),
    Output("pending-delete-route-id", "data", allow_duplicate=True),
    Input("cancel-delete-route-modal-btn", "n_clicks"),
    prevent_initial_call=True,
)
def close_delete_route_modal(cancel_n):
    if not cancel_n:
        return dash.no_update, dash.no_update
    return "modal-overlay hidden swal-overlay", None


@app.callback(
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


@app.callback(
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


@app.callback(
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


# ---------- ADD CAMERA MODAL OPEN/CLOSE ----------
@app.callback(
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


@app.callback(
    Output("edit-camera-modal", "className"),
    Output("edit-camera-code", "value"),
    Output("edit-camera-name", "value"),
    Output("edit-camera-route-id", "value"),
    Output("edit-camera-source-type", "value"),
    Output("edit-camera-source-url", "value"),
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
            return (dash.no_update,) * 7

        camera_code = trig.get("index")
        try:
            resp = requests.get(f"{API_INTERNAL_URL}/cameras/{camera_code}", timeout=2)
            resp.raise_for_status()
            cam = resp.json()
        except Exception:
            return "modal-overlay", camera_code, "", "", None, "", None

        return (
            "modal-overlay",
            cam.get("camera_code") or camera_code,
            cam.get("name") or "",
            cam.get("route_id") or "",
            cam.get("source_type") or None,
            cam.get("source_url") or "",
            cam.get("is_active") if cam.get("is_active") is not None else None,
        )

    # Fermer explicitement uniquement sur close/cancel/confirm (évite le flicker)
    if trig in (
        "close-edit-camera-modal-btn",
        "cancel-edit-camera-modal-btn",
        "confirm-edit-camera-modal-btn",
    ) and triggered_value:
        return "modal-overlay hidden", "", "", "", None, "", None

    return (dash.no_update,) * 7


# ---------- UPDATE / DELETE CAMERA ----------
@app.callback(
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
    is_active,
):
    trig = ctx.triggered_id
    triggered_value = ctx.triggered[0]["value"] if ctx.triggered else None

    # UPDATE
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


# ---------- CREATE CAMERA ----------
@app.callback(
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
    State("add-camera-active", "value"),
    prevent_initial_call=True,
)
def create_camera(n, code, name, route_id, source_type, source_url, is_active):
    if not n:
        return dash.no_update, dash.no_update, dash.no_update, dash.no_update, dash.no_update, dash.no_update

    if not code or not name or not route_id or not source_type or not source_url:
        return str(time.time()), dash.no_update, dash.no_update, dash.no_update, dash.no_update, dash.no_update

    payload = {
        "camera_code": code,
        "name": name,
        "route_id": route_id,
        "source_type": source_type,
        "source_url": source_url,
        "is_active": True if is_active is None else bool(is_active),
    }

    ok = False
    try:
        resp = requests.post(f"{API_INTERNAL_URL}/cameras/", json=payload, timeout=2)
        ok = 200 <= resp.status_code < 300
    except Exception as e:
        print("Error creating camera:", e)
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
    return (
        str(time.time()),
        "modal-overlay swal-overlay swal--error",
        f"Failed to create camera {code}.",
        "error",
        True,
        0,
    )


# ---------- CONFIRM DELETE CAMERA (custom modal) ----------
@app.callback(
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


@app.callback(
    Output("confirm-delete-camera-modal", "className", allow_duplicate=True),
    Output("pending-delete-camera-code", "data", allow_duplicate=True),
    Input("cancel-delete-camera-modal-btn", "n_clicks"),
    prevent_initial_call=True,
)
def close_delete_camera_modal(cancel_n):
    if not cancel_n:
        return dash.no_update, dash.no_update
    return "modal-overlay hidden swal-overlay", None


@app.callback(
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


@app.callback(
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


@app.callback(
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


# ---------- START/STOP LIVE (RabbitMQ commands) ----------
@app.callback(
    Output("cameras-action-done", "children", allow_duplicate=True),
    Input({"type": "cam-start", "index": ALL}, "n_clicks"),
    Input({"type": "cam-stop", "index": ALL}, "n_clicks"),
    prevent_initial_call=True,
)
def camera_live_controls(starts, stops):
    trig = ctx.triggered_id
    if not isinstance(trig, dict):
        return dash.no_update

    camera_code = trig.get("index")
    if not camera_code:
        return dash.no_update

    try:
        if trig.get("type") == "cam-start":
            requests.post(f"{API_INTERNAL_URL}/cameras/{camera_code}/start-live", timeout=1.2)
        elif trig.get("type") == "cam-stop":
            requests.post(f"{API_INTERNAL_URL}/cameras/{camera_code}/stop-live", timeout=1.2)
    except Exception as e:
        print("Error sending live command:", e)

    return str(time.time())


if __name__ == "__main__":
    app.run(debug=True, host="0.0.0.0", port=8050)
