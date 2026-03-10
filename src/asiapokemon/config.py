import os

BASE_URL = "https://asia.pokemon-card.com"
SEARCH_PAGE_PATH = "/id/card-search/"
LIST_PAGE_PATH = "/id/card-search/list/"
DETAIL_PAGE_PATH = "/id/card-search/detail/"
IMAGE_URL_TEMPLATE = BASE_URL + "/id/card-img/id{padded_id}.png"

# Rate limiting
REQUEST_DELAY_SECONDS = 0.5
REQUEST_TIMEOUT_SECONDS = 15
MAX_RETRIES = 3
RETRY_BASE_DELAY_SECONDS = 2

# User agent
USER_AGENT = "PokemonTCG-ID-Scraper/1.0 (Educational/Research)"

# Output paths
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATA_DIR = os.path.join(PROJECT_ROOT, "data", "asiapokemon")
EXPANSIONS_DIR = os.path.join(DATA_DIR, "expansions")
ALL_CARDS_FILE = os.path.join(DATA_DIR, "all-cards.json")
PROGRESS_FILE = os.path.join(DATA_DIR, "progress.json")
