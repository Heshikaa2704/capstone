from functools import lru_cache
import os
from pathlib import Path
import secrets
from urllib.parse import urlsplit

from dotenv import dotenv_values, set_key


ENV_PATH = Path(__file__).resolve().parents[1] / ".env"
JWT_ALGORITHM = "HS256"
ACCESS_TOKEN_MINUTES = 30
DEFAULT_CORS_ORIGINS = "http://127.0.0.1:5173,http://localhost:5173"


@lru_cache(maxsize=1)
def get_settings() -> tuple[str, tuple[str, ...]]:
	values = dotenv_values(ENV_PATH)
	secret = os.environ.get("JWT_SECRET_KEY") or values.get("JWT_SECRET_KEY")
	if not secret:
		secret = secrets.token_urlsafe(48)
		if not ENV_PATH.exists():
			ENV_PATH.touch(mode=0o600)
		set_key(str(ENV_PATH), "JWT_SECRET_KEY", secret)
		os.chmod(ENV_PATH, 0o600)
	if len(secret.encode("utf-8")) < 32:
		raise ValueError("JWT_SECRET_KEY must contain at least 32 bytes")
	origins = os.environ.get("CORS_ORIGINS", values.get("CORS_ORIGINS") or DEFAULT_CORS_ORIGINS)
	configured_origins = tuple(origin.strip() for origin in origins.split(",") if origin.strip())
	for origin in configured_origins:
		parsed = urlsplit(origin)
		if (parsed.scheme not in {"http", "https"} or not parsed.hostname or "*" in origin
				or parsed.username or parsed.password or parsed.path or parsed.query or parsed.fragment):
			raise ValueError("CORS_ORIGINS must contain explicit HTTP(S) origins")
	return secret, configured_origins