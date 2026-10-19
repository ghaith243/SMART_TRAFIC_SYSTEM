import os

# Server-side calls (Dash callbacks) go to the internal address; the browser (camera streams) uses the
# public one, which is a relative "/api" behind the reverse proxy.
API_INTERNAL_URL = os.getenv("API_INTERNAL_URL", "http://localhost:8000")
API_PUBLIC_URL = os.getenv("API_PUBLIC_URL", API_INTERNAL_URL)
API_AUTH_URL = os.getenv("API_AUTH_URL", API_INTERNAL_URL)

PAGE_SIZE = 5
