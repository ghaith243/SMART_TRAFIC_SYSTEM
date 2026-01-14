import dash
from layouts import build_layout

app = dash.Dash(
    __name__,
    suppress_callback_exceptions=True,
    external_stylesheets=[
        "https://unpkg.com/leaflet@1.9.4/dist/leaflet.css",
    ],
)


server = app.server


app.layout = build_layout(app)

import callbacks 


if __name__ == "__main__":
    app.run(
        debug=True,
        dev_tools_ui=False,
        dev_tools_props_check=False,
        host="0.0.0.0",
        port=8050,
    )
