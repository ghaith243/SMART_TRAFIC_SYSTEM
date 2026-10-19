import json

from backend.services.redis_camera_service import redis_client
from backend.utils.clock import utcnow


def test_security_headers_on_json_and_streaming_responses(client):
    response = client.get("/health")
    assert response.json() == {"status": "ok"}
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
    assert response.headers["referrer-policy"] == "no-referrer"

    with client.stream("GET", "/cameras/NOPE/annotated-stream") as stream:
        assert stream.headers["content-type"].startswith("multipart/x-mixed-replace")
        assert stream.headers["x-content-type-options"] == "nosniff"
        chunk = next(stream.iter_bytes())
        assert chunk.startswith(b"--frame")


def test_auth_responses_are_not_cacheable(client, admin_headers):
    response = client.get("/auth/me", headers=admin_headers)
    assert response.headers["cache-control"] == "no-store"
    assert client.get("/users/", headers=admin_headers).headers["cache-control"] == "no-store"


def test_cors_only_for_configured_origins(client):
    allowed = client.options(
        "/routes/",
        headers={"Origin": "http://localhost:8050", "Access-Control-Request-Method": "GET"},
    )
    assert allowed.headers.get("access-control-allow-origin") == "http://localhost:8050"
    other = client.get("/routes/", headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in other.headers


def test_video_stream_cannot_leave_the_videos_folder(client):
    redis_client.setex("camera:frame:EVIL", 60, json.dumps({
        "camera_code": "EVIL", "video_filename": "/etc/passwd", "timestamp": utcnow().isoformat(),
        "vehicle_count": 0, "avg_speed_kmh": 0, "congestion_level": "low",
    }))
    response = client.get("/stream/EVIL", headers={"Range": "bytes=0-199"})
    assert b"root:" not in response.content
    assert response.headers["content-type"] == "video/mp4"

    redis_client.setex("camera:frame:EVIL", 60, json.dumps({
        "camera_code": "EVIL", "video_filename": "../../etc/passwd", "timestamp": utcnow().isoformat(),
        "vehicle_count": 0, "avg_speed_kmh": 0, "congestion_level": "low",
    }))
    assert b"root:" not in client.get("/stream/EVIL", headers={"Range": "bytes=0-199"}).content
    redis_client.delete("camera:frame:EVIL")


def test_video_stream_supports_range_requests_and_default_video(client):
    partial = client.get("/stream/UNKNOWN_CAMERA", headers={"Range": "bytes=0-99"})
    assert partial.status_code == 206 and len(partial.content) == 100
    assert partial.headers["content-type"] == "video/mp4"
    assert partial.headers.get("accept-ranges") == "bytes"


def test_latest_jpeg_falls_back_to_a_blank_image(client):
    response = client.get("/cameras/NOPE/latest-jpeg")
    assert response.status_code == 200 and response.headers["content-type"] == "image/jpeg"
    assert response.content.startswith(b"\xff\xd8")


def test_openapi_lists_the_bearer_scheme(client):
    spec = client.get("/openapi.json").json()
    assert "HTTPBearer" in spec["components"]["securitySchemes"]


def test_oversized_bodies_are_refused_before_parsing(client):
    huge = b'{"message": "' + b"x" * (2 * 1024 * 1024) + b'"}'
    response = client.post("/chat/ask", content=huge, headers={"Content-Type": "application/json"})
    assert response.status_code == 413
    assert response.json() == {"detail": "Request body too large"}
    assert client.post("/chat/ask", json={"message": "bonjour"}).status_code == 200  # still alive


def test_api_docs_are_served_only_when_enabled(client):
    # conftest enables them; the compose default is off.
    assert client.get("/openapi.json").status_code == 200


def test_nul_bytes_are_a_client_error_not_a_crash(client, admin_headers):
    assert client.get("/routes/%00").status_code == 400
    assert client.get("/routes/", params={"x": "a\x00b"}).status_code == 400
    response = client.post("/routes/", json={"id": "NULTEST", "name": "bad\u0000name"}, headers=admin_headers)
    assert response.status_code in (400, 422), response.text
    assert client.get("/routes/NULTEST").status_code == 404
    assert client.post("/chat/ask", json={"message": "bon\u0000jour"}).status_code in (200, 400)
