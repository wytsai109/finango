import os
from dotenv import load_dotenv

# Load environment variables from .env file (supports running from root or cli_notifier dir)
parent_env = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".env"))
if os.path.exists(parent_env):
    load_dotenv(parent_env)
else:
    load_dotenv()

class Config:
    SENDER_EMAIL = os.getenv("SENDER_EMAIL")
    SENDER_PASSWORD = os.getenv("SENDER_PASSWORD")
    RECEIVER_EMAIL = os.getenv("RECEIVER_EMAIL")

    try:
        TARGET_PRICE_2492 = float(os.getenv("TARGET_PRICE_2492", "160.0"))
    except ValueError:
        TARGET_PRICE_2492 = 160.0

    try:
        CHECK_INTERVAL_MINUTES = int(os.getenv("CHECK_INTERVAL_MINUTES", "10"))
    except ValueError:
        CHECK_INTERVAL_MINUTES = 10

    # Handle string boolean parsing
    skip_market_str = os.getenv("SKIP_MARKET_CHECK", "False").lower()
    SKIP_MARKET_CHECK = skip_market_str in ("true", "1", "t", "yes")

    @classmethod
    def validate(cls):
        if not cls.SENDER_EMAIL or not cls.SENDER_PASSWORD or not cls.RECEIVER_EMAIL:
            raise ValueError("Email configuration is missing in environment variables (.env)")

config = Config()
