import os


API_PUBLIC_URL = os.getenv("API_PUBLIC_URL", "http://localhost:8000")
API_INTERNAL_URL = os.getenv("API_INTERNAL_URL", API_PUBLIC_URL)
API_AUTH_URL = os.getenv("API_AUTH_URL", API_PUBLIC_URL)

PAGE_SIZE = 5
