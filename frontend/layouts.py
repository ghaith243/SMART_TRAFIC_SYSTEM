from dash import html, dcc
import dash_leaflet as dl


def build_top_navbar(app, logout_id="logout-btn"):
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
                                        id="admin-profile-btn",
                                        children=html.Img(
                                            src=app.get_asset_url("icons/profile.svg"),
                                            className="top-navbar__icon-svg",
                                            alt="Profile",
                                        ),
                                    ),
                                    html.Div(
                                        id="admin-profile-menu",
                                        className="top-navbar__profile-menu",
                                        children=[
                                            html.Button(
                                                "Logout",
                                                id="logout-btn-admin",
                                                className="top-navbar__logout",
                                                type="button",
                                            ),
                                        ],
                                    ),
                                ],
                            ),
                        ],
                    ),
                ],
            ),
        ],
    )


def build_sidebar(app):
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
                        html.Li(
                            className="menu-item",
                            children=dcc.Link(
                                id="nav-users",
                                className="menu-link",
                                href="/admin/users",
                                children=[
                                    html.Img(
                                        id="ico-users",
                                        src=app.get_asset_url("icons/profile.svg"),
                                        className="nav-ico",
                                        alt="Users icon",
                                    ),
                                    html.Span("Users", className="menu-label"),
                                ],
                            ),
                        ),
                    ],
                ),
            ),
        ],
    )


def build_user_sidebar(app):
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
                                    html.Span("Map", className="menu-label"),
                                ],
                            ),
                        ),
                    ],
                ),
            ),
        ],
    )


def build_login_page(app):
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
                            html.H1(id="login-title", children="Nice to see you again"),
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
                                    html.Br(),
                                    dcc.Link("Admin login", href="/admin/login"),
                                ],
                            ),
                        ],
                    )
                ],
            )
        ],
    )


def build_signup_page(app):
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
                                                    html.Label(
                                                        "Confirm Password",
                                                        htmlFor="signup-confirm-password",
                                                    ),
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


# =========================
# USER HOME = MAP + STREAM
# =========================
def build_user_page(app):
    return html.Div(
        className="user-map-page",
        children=[
            html.Div(
                id="user-map-wrapper",
                className="user-map-wrapper",
                children=[
                    dl.Map(
                        id="user-map",
                        className="user-leaflet-map",
                        center=[36.8065, 10.1815],
                        zoom=12,
                        zoomControl=False,
                        style={"height": "100%", "width": "100%"},
                        children=[
                            dl.TileLayer(
                                url="https://tile.openstreetmap.org/{z}/{x}/{y}.png",
                                attribution="© OpenStreetMap contributors",
                                maxZoom=19,
                            ),
                            dl.Polyline(
                                id="user-path-distance-outline",
                                positions=[],
                                color="#ffffff",
                                weight=10,
                                opacity=0.95,
                                lineCap="round",
                                lineJoin="round",
                            ),
                            dl.Polyline(
                                id="user-path-distance-line",
                                positions=[],
                                color="#1a73e8",
                                weight=6,
                                opacity=1,
                                lineCap="round",
                                lineJoin="round",
                            ),
                            dl.Polyline(
                                id="user-path-congestion-outline",
                                positions=[],
                                color="#ffffff",
                                weight=0,
                                opacity=0,
                                lineCap="round",
                                lineJoin="round",
                            ),
                            dl.Polyline(
                                id="user-path-congestion-line",
                                positions=[],
                                color="#7c3aed",
                                weight=4,
                                opacity=0.95,
                                dashArray="10 10",
                                lineCap="round",
                                lineJoin="round",
                            ),
                            dl.CircleMarker(
                                id="user-path-start",
                                center=[0, 0],
                                radius=8,
                                color="#1d4ed8",
                                fill=True,
                                fillColor="#ffffff",
                                fillOpacity=1,
                                weight=3,
                                opacity=0,
                            ),
                            dl.CircleMarker(
                                id="user-path-end",
                                center=[0, 0],
                                radius=8,
                                color="#ef4444",
                                fill=True,
                                fillColor="#ef4444",
                                fillOpacity=1,
                                weight=3,
                                opacity=0,
                            ),
                            dl.LayerGroup(id="user-map-layer"),
                        ],
                    )
                ],
            ),

            html.Button(
                "Fullscreen",
                id="user-map-fullscreen-btn",
                className="user-map-fullscreen-btn",
                type="button",
            ),

            html.Div(
                className="user-map-topbar",
                children=[
                    html.Div(
                        id="user-map-search-card",
                        className="user-map-search-card",
                        children=[
                            html.Div(
                                className="user-map-search-row",
                                children=[
                                    html.Div(
                                        className="user-map-directions-panel",
                                        children=[
                                            html.Div(
                                                className="user-map-directions-row user-map-directions-row-start",
                                                children=[
                                                    html.Div(
                                                        className="user-map-direction-dot user-map-direction-dot-start"
                                                    ),
                                                    dcc.Input(
                                                        id="user-location-start",
                                                        type="text",
                                                        placeholder="Choisissez un point de depart ou cliquez",
                                                        className="user-map-start-input",
                                                        value="",
                                                    ),
                                                ],
                                            ),
                                            html.Div(
                                                className="user-map-directions-row user-map-directions-row-end",
                                                children=[
                                                    html.Div(
                                                        className="user-map-direction-dot user-map-direction-dot-end"
                                                    ),
                                                    html.Div(
                                                        className="user-map-search-input-wrap",
                                                        children=[
                                                            dcc.Input(
                                                                id="user-location-search",
                                                                type="text",
                                                                placeholder="Rechercher dans Google Maps",
                                                                className="user-map-search-input",
                                                                value="",
                                                            ),
                                                            html.Button(
                                                                id="user-location-search-btn",
                                                                className="user-map-search-btn",
                                                                type="button",
                                                                children=html.Img(
                                                                    src=app.get_asset_url("icons/search.svg"),
                                                                    className="user-map-search-icon",
                                                                    alt="Search",
                                                                ),
                                                            ),
                                                        ],
                                                    ),
                                                ],
                                            ),
                                        ],
                                    ),
                                    html.Button(
                                        id="user-location-directions-btn",
                                        className="user-map-directions-btn",
                                        type="button",
                                        children=html.Img(
                                            src=app.get_asset_url("icons/directions.svg"),
                                            className="user-map-directions-icon",
                                            alt="Directions",
                                        ),
                                    ),
                                ],
                            ),
                            html.Span(
                                id="user-location-search-error",
                                className="user-map-search-error",
                            ),
                            html.Div(
                                id="user-search-history-list",
                                className="user-map-history-list",
                            ),
                        ],
                    ),
                    html.Div(
                        className="user-map-actions",
                        children=[
                            html.Button(
                                id="user-notifications-btn",
                                className="user-map-icon-btn",
                                title="Notifications",
                                children=html.Img(
                                    src=app.get_asset_url("icons/bell.svg"),
                                    alt="Notifications",
                                ),
                            ),
                            html.Div(
                                className="user-map-profile",
                                children=[
                                    html.Button(
                                        id="user-profile-btn",
                                        className="user-map-icon-btn",
                                        title="Profile",
                                        children=html.Img(
                                            src=app.get_asset_url("icons/profile.svg"),
                                            alt="Profile",
                                        ),
                                    ),
                                    html.Div(
                                        id="user-profile-menu",
                                        className="user-profile-menu",
                                        children=[
                                            html.Button(
                                                "Logout",
                                                id="logout-btn-user",
                                                className="user-profile-logout",
                                                type="button",
                                            ),
                                        ],
                                    ),
                                ],
                            ),
                        ],
                    ),
                ],
            ),

            html.Div(
                className="user-map-legend",
                children=[
                    html.Div(
                        className="user-map-legend-item",
                        children=[
                            html.Span(className="user-map-legend-swatch user-map-legend-swatch-distance"),
                            html.Span("Distance seulement", className="user-map-legend-label"),
                        ],
                    ),
                    html.Div(
                        className="user-map-legend-item",
                        children=[
                            html.Span(className="user-map-legend-swatch user-map-legend-swatch-congestion"),
                            html.Span("Distance + congestion", className="user-map-legend-label"),
                        ],
                    ),
                ],
            ),
            html.Div(
                className="user-map-panel user-map-panel-left",
                style={"display": "none"},
                children=[
                    html.Div(
                        className="user-path-card",
                        children=[
                            html.Div("Shortest Path", className="user-panel-title"),
                            html.Div(
                                className="user-path-controls",
                                children=[
                                    dcc.Dropdown(
                                        id="path-start-node",
                                        options=[],
                                        placeholder="Start node",
                                        clearable=True,
                                    ),
                                    dcc.Dropdown(
                                        id="path-end-node",
                                        options=[],
                                        placeholder="End node",
                                        clearable=True,
                                    ),
                                    html.Button(
                                        "Find",
                                        id="path-find-btn",
                                        className="user-path-btn",
                                        type="button",
                                    ),
                                ],
                            ),
                            html.Div(id="path-result", className="user-path-result"),
                        ],
                    ),
                ],
            ),

            html.Div(
                className="user-map-panel user-map-panel-right",
                children=[
                    html.Div(
                        id="user-camera-card",
                        className="user-camera-card",
                        style={"display": "none"},
                        children=[
                            html.Div(
                                className="user-camera-header",
                                children=[
                                    html.H3(id="selected-camera-title", children="Select a camera"),
                                ],
                            ),
                            html.Div(
                                className="user-camera-frame",
                                children=[
                                    html.Img(
                                        id="selected-camera-stream",
                                        src="",
                                        className="user-stream-video",
                                        style={"display": "none"},
                                        alt="camera stream",
                                    )
                                ],
                            ),
                            html.Div(
                                id="selected-camera-meta",
                                className="user-stream-meta",
                                children="Click on a camera marker to view the detection stream.",
                            ),
                        ],
                    ),
                ],
            ),
            html.Div(
                id="user-chat-shell",
                className="user-chat-shell closed",
                children=[
                    html.Button(
                        id="chatbot-toggle-btn",
                        className="user-chat-fab",
                        type="button",
                        children=html.Img(
                            src=app.get_asset_url("icons/chat.svg"),
                            className="user-chat-fab-icon",
                            alt="Chat",
                        ),
                    ),
                    html.Div(
                        className="user-chat-panel",
                        children=[
                            html.Div(
                                className="user-chat-card",
                                children=[
                                    html.Div(
                                        className="user-chat-header",
                                        children=[
                                            html.Div("Traffic Assistant", className="user-panel-title"),
                                            html.Button(
                                                id="chatbot-close-btn",
                                                className="user-chat-close",
                                                type="button",
                                                children="x",
                                            ),
                                        ],
                                    ),
                                    html.Div(
                                        className="user-chat-input-row",
                                        children=[
                                            dcc.Input(
                                                id="chatbot-message",
                                                type="text",
                                                placeholder="Ex: rue khaznadar, est-ce qu'il y a un bouchon ?",
                                                className="user-chat-input",
                                                value="",
                                            ),
                                            html.Button(
                                                id="chatbot-send-btn",
                                                className="user-chat-send",
                                                type="button",
                                                children=html.Img(
                                                    src=app.get_asset_url("icons/send.svg"),
                                                    className="user-chat-send-icon",
                                                    alt="Send",
                                                ),
                                            ),
                                        ],
                                    ),
                                    html.Div(id="chatbot-status-pill", className="user-chat-status-pill"),
                                    html.Div(id="chatbot-response-text", className="user-chat-response"),
                                    html.Div(id="chatbot-response-meta", className="user-chat-meta"),
                                    html.Div(id="chatbot-suggestions", className="user-chat-suggestions"),
                                ],
                            )
                        ],
                    ),
                ],
            ),
        ],
    )


# ======= EXISTING ADMIN PAGES (unchanged) =======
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
                            html.Div(id="cameras-tiles", className="camera-grid-inner"),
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


def build_users_page():
    return html.Div(
        className="container",
        children=[
            html.Div(
                className="card",
                children=[
                    html.Div(
                        className="header",
                        children=[
                            html.H1("Users Management", className="title"),
                            html.Div(
                                className="btn-right",
                                children=[
                                    html.Div(
                                        className="top-navbar__search-wrapper",
                                        children=[
                                            html.Div(
                                                className="top-navbar__search-container",
                                                children=[
                                                    dcc.Input(
                                                        id="users-search",
                                                        type="search",
                                                        placeholder="Search by username or email",
                                                        className="top-navbar__search-input",
                                                    ),
                                                ],
                                            ),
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
                                                html.Th("ID"),
                                                html.Th("Username"),
                                                html.Th("Email"),
                                                html.Th("Role"),
                                                html.Th("Active"),
                                                html.Th("Created At"),
                                            ]
                                        )
                                    ),
                                    html.Tbody(id="users-table-body", children=[]),
                                ],
                            )
                        ],
                    ),
                    html.Div(
                        id="users-pagination-wrapper",
                        className="d-flex justify-content-center mt-4",
                        children=[],
                    ),
                ],
            )
        ],
    )


def build_add_route_modal():
    return html.Div(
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
                                "Ч-",
                                id="close-add-route-modal-btn",
                                className="close-btn",
                                type="button",
                            ),
                        ],
                    ),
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
                                "Add Route",
                                id="confirm-add-route-modal-btn",
                                className="btn-btn btn-btn-primary",
                                type="button",
                            ),
                            html.Button(
                                "Cancel",
                                id="cancel-add-route-modal-btn",
                                className="btn-btn btn-btn-secondary",
                                type="button",
                            ),
                        ],
                    ),
                ],
            )
        ],
    )


def build_edit_route_modal():
    return html.Div(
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
                                "Ч-",
                                id="close-edit-route-modal-btn",
                                className="close-btn",
                                type="button",
                            ),
                        ],
                    ),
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
                                "Save Changes",
                                id="confirm-edit-route-modal-btn",
                                className="btn-btn btn-btn-primary",
                                type="button",
                            ),
                            html.Button(
                                "Cancel",
                                id="cancel-edit-route-modal-btn",
                                className="btn-btn btn-btn-secondary",
                                type="button",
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
                        className="form-group",
                        children=[
                            dcc.Input(id="add-camera-lat", type="number", placeholder=" "),
                            html.Label("Latitude", htmlFor="add-camera-lat"),
                        ],
                    ),
                    html.Div(
                        className="form-group",
                        children=[
                            dcc.Input(id="add-camera-lon", type="number", placeholder=" "),
                            html.Label("Longitude", htmlFor="add-camera-lon"),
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
                        className="form-group",
                        children=[
                            dcc.Input(id="edit-camera-lat", type="number", placeholder=" "),
                            html.Label("Latitude", htmlFor="edit-camera-lat"),
                        ],
                    ),
                    html.Div(
                        className="form-group",
                        children=[
                            dcc.Input(id="edit-camera-lon", type="number", placeholder=" "),
                            html.Label("Longitude", htmlFor="edit-camera-lon"),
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
                    html.Div(id="routes-feedback-message", className="swal-title"),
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
                    html.Div(id="cameras-feedback-message", className="swal-title"),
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


def build_routes_page(app):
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
                                        className="top-navbar__search-wrapper",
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
        ],
    )


def build_layout(app):
    return html.Div(
        className="app-root",
        children=[
            dcc.Location(id="url", refresh=False),

            # Stores auth
            dcc.Store(id="auth-token", storage_type="local"),
            dcc.Store(id="auth-username", storage_type="local"),
            dcc.Store(id="auth-role", storage_type="local"),

            # Admin stores
            dcc.Store(id="current-page", data=1),
            dcc.Store(id="users-current-page", data=1),
            dcc.Store(id="signup-msg-timer", data=0),
            dcc.Store(id="pending-delete-route-id"),
            dcc.Store(id="pending-delete-camera-code"),
            dcc.Store(id="routes-feedback-status"),
            dcc.Store(id="cameras-feedback-status"),
            dcc.Interval(id="routes-feedback-autoclose", interval=2500, n_intervals=0, disabled=True),
            dcc.Interval(id="cameras-feedback-autoclose", interval=2500, n_intervals=0, disabled=True),
            html.Div(id="routes-action-done", style={"display": "none"}),
            html.Div(id="cameras-action-done", style={"display": "none"}),

            # USER MAP stores
            dcc.Store(id="user-map-center", data={"lat": 36.8065, "lon": 10.1815}),
            dcc.Store(id="user-map-zoom", data=12),
            dcc.Store(id="user-map-fullscreen", data=False),
            dcc.Store(id="selected-camera", data=None),
            dcc.Store(id="cameras-cache", data=[]),
            dcc.Store(id="user-path-store", data=None),
            dcc.Store(id="user-search-history-store", data=[]),
            dcc.Store(id="user-directions-open", data=False),
            dcc.Store(id="chatbot-response-store", data=None),
            dcc.Store(id="chatbot-open", data=False),
            dcc.Store(id="user-geo-request", data=None),
            dcc.Store(id="user-geo-store", data=None),
            dcc.Interval(id="user-map-interval", interval=10 * 1000, n_intervals=0),
            html.Div(id="user-welcome", style={"display": "none"}),
            html.Div(id="user-map-resize-signal", style={"display": "none"}),
            dcc.Interval(id="splash-timer", interval=1500, n_intervals=0, disabled=True),
            dcc.Store(id="splash-target", data=""),

            # ===== SPLASH =====
            html.Div(
                id="page-splash",
                className="splash-screen",
                style={"display": "none"},
                children=[
                    html.Img(
                        src=app.get_asset_url("icons/logo.png"),
                        className="splash-logo",
                        alt="Smart Traffic",
                    )
                ],
            ),

            # ===== ADMIN CONTAINER =====
            html.Div(
                id="admin-container",
                style={"display": "none"},
                children=[
                    build_top_navbar(app, "logout-btn"),
                    html.Div(
                        id="app-shell",
                        className="app-shell sidebar-open",
                        children=[
                            build_sidebar(app),
                            html.Main(
                                id="app-content",
                                className="app-content",
                                children=[
                                    html.Div(id="page-routes", children=build_routes_page(app)),
                                    html.Div(
                                        id="page-cameras",
                                        children=build_cameras_page(),
                                        style={"display": "none"},
                                    ),
                                    html.Div(
                                        id="page-users",
                                        children=build_users_page(),
                                        style={"display": "none"},
                                    ),
                                ],
                            ),
                        ],
                    ),
                    build_add_route_modal(),
                    build_edit_route_modal(),
                    build_add_camera_modal(),
                    build_edit_camera_modal(),
                    build_confirm_delete_route_modal(),
                    build_routes_feedback_modal(),
                    build_confirm_delete_camera_modal(),
                    build_cameras_feedback_modal(),
                ],
            ),

            # ===== AUTH PAGES =====
            html.Div(id="page-login", children=build_login_page(app), style={"display": "none"}),
            html.Div(id="page-signup", children=build_signup_page(app), style={"display": "none"}),

            # ===== USER CONTAINER =====
            html.Div(
                id="user-container",
                style={"display": "none"},
                children=[html.Div(id="page-user-home", children=build_user_page(app))],
            ),
        ],
    )
