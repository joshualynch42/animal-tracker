"""Tunable constants for the Movebank feed pipeline (project plan decision 9)."""

from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[3]
REPO_ROOT = BACKEND_DIR.parent
FEED_DATA_DIR = REPO_ROOT / "frontend" / "public" / "data"
STATE_DIR = BACKEND_DIR / "state"
TMP_DATA_DIR = REPO_ROOT / "tmp_data"

WINDOW_DAYS = 60
MIN_POINTS = 6
MAX_BAD_FRACTION = 0.2
MAX_ANIMALS = 50
BOOTSTRAP_MAX_STUDIES = 2
BOOTSTRAP_RECENT_DAYS = 7
UPDATE_WINDOW_HOURS = 26

# Birds and turtles rarely exceed ~200 km/h, so faster jumps are treated as bad fixes.
MAX_SPEED_KMH = 200.0

REQUEST_INTERVAL_SECONDS = 3.0
REQUEST_TIMEOUT_SECONDS = 300
MAX_ATTEMPTS = 6
BASE_BACKOFF_SECONDS = 5
RETRYABLE_STATUSES = frozenset({429, 503})

PROFILE_REQUEST_INTERVAL_SECONDS = 0.5
PROFILE_REQUEST_TIMEOUT_SECONDS = 30
RESTORE_TIMEOUT_SECONDS = 60
IMAGE_MAX_PX = 800
IMAGE_JPEG_QUALITY = 85
USER_AGENT = "animal-tracker/0.1 (personal project; contact via repository owner)"

GEMINI_API_KEY_ENV = "GEMINI_API_KEY"
GEMINI_MODEL = "gemini-3.5-flash-lite"
GEMINI_API_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
GEMINI_REQUEST_INTERVAL_SECONDS = 4.0
GEMINI_REQUEST_TIMEOUT_SECONDS = 60
MIN_QUOTE_CHARS = 20
LLM_MIN_CONFIDENCE = 0.9
FACT_RETRY_DAYS = 7
IMAGE_RETRY_DAYS = 1

# Wikipedia article titles for species whose name is a genus or otherwise ambiguous, by slug.
WIKIPEDIA_TITLE_OVERRIDES = {"anser": "Bean goose"}
