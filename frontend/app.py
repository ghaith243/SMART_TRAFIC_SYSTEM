import dash
from flask import redirect

from layouts import build_layout
from dash import dcc

app = dash.Dash(
    __name__,
    suppress_callback_exceptions=True,
    external_stylesheets=[
        "https://unpkg.com/leaflet@1.9.4/dist/leaflet.css",
    ],
)


server = app.server


@server.route("/")
def _root_redirect():
    return redirect("/login")


app.layout = build_layout(app)

# Register callbacks after app is created.
import callbacks  # noqa: E402


if __name__ == "__main__":
    app.run(debug=True, host="0.0.0.0", port=8050)
