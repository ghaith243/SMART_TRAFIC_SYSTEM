import os

import dash
import flask
from werkzeug.middleware.proxy_fix import ProxyFix

from layouts import build_layout

app = dash.Dash(
    __name__,
    suppress_callback_exceptions=True,
    external_stylesheets=[
        {
            "href": "https://unpkg.com/leaflet@1.9.4/dist/leaflet.css",
            "rel": "stylesheet",
            "integrity": "sha256-p4NxAoJBhIIN+hmNHrzRCf9tD/miZyoHS5obTRR9BMY=",
            "crossorigin": "",
        },
    ],
)


server = app.server
# Callback payloads are small JSON documents; anything bigger is abuse.
server.config["MAX_CONTENT_LENGTH"] = 1024 * 1024

# Behind the reverse proxy the real client address arrives in X-Forwarded-For; trust exactly that many hops.
_proxy_hops = int(os.getenv("TRUSTED_PROXY_COUNT", "0") or 0)
if _proxy_hops > 0:
    server.wsgi_app = ProxyFix(server.wsgi_app, x_for=_proxy_hops, x_proto=_proxy_hops, x_host=_proxy_hops)


@server.before_request
def _reject_unknown_callbacks():
    """Garbage posted to the callback endpoint gets a quiet 400 instead of a logged traceback."""
    if flask.request.path.endswith("/_dash-update-component"):
        body = flask.request.get_json(silent=True)
        # Dash 3 copies the global registry into app.callback_map on the first request.
        known = app.callback_map or dash._callback.GLOBAL_CALLBACK_MAP
        if not isinstance(body, dict) or body.get("output") not in known:
            return flask.jsonify({"error": "unknown callback"}), 400
    return None


@server.after_request
def _security_headers(response):
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    # Map tile servers want to know the site (origin only); paths and query strings are never sent.
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    return response


app.layout = build_layout(app)

import callbacks  # noqa: E402,F401  (registers the callbacks)


if __name__ == "__main__":
    # Development server only; the Docker image runs gunicorn (see Dockerfile).
    debug = os.getenv("DASH_DEBUG", "false").lower() in ("1", "true", "yes")
    app.run(
        debug=debug,
        dev_tools_ui=False,
        host=os.getenv("DASH_HOST", "127.0.0.1"),
        port=int(os.getenv("DASH_PORT", "8050")),
    )
