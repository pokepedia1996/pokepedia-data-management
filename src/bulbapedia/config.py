import os

BASE_URL = "https://bulbapedia.bulbagarden.net"
INDEX_PAGE_PATH = "/wiki/Pok%C3%A9mon_in_Indonesia"

# Rate limiting
REQUEST_DELAY_SECONDS = 0.5
REQUEST_TIMEOUT_SECONDS = 15
MAX_RETRIES = 3
RETRY_BASE_DELAY_SECONDS = 2

# User agent
USER_AGENT = "PokemonTCG-ID-Scraper/1.0 (Educational/Research)"

# Output paths
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATA_DIR = os.path.join(PROJECT_ROOT, "data", "bulbapedia")
EXPANSIONS_DIR = os.path.join(DATA_DIR, "expansions")
PROGRESS_FILE = os.path.join(DATA_DIR, "progress.json")
