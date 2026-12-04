from datetime import datetime, timedelta, timezone

import jwt
from pwdlib import PasswordHash
from pwdlib.exceptions import HashVerificationError, UnknownHashError

from app.config import ACCESS_TOKEN_MINUTES, JWT_ALGORITHM, get_settings


password_hasher = PasswordHash.recommended()
DUMMY_HASH = password_hasher.hash("netpulse-dummy-password-not-an-account")


def hash_password(password: str) -> str:
	return password_hasher.hash(password)


def verify_password(password: str, hashed_password: str) -> bool:
	try:
		return password_hasher.verify(password, hashed_password)
	except (HashVerificationError, UnknownHashError, ValueError, TypeError):
		password_hasher.verify(password, DUMMY_HASH)
		return False


def create_access_token(user_id: int) -> str:
	now = datetime.now(timezone.utc)
	return jwt.encode({"sub": str(user_id), "iat": now,
		"exp": now + timedelta(minutes=ACCESS_TOKEN_MINUTES)},
		get_settings()[0], algorithm=JWT_ALGORITHM)


def decode_access_token(token: str) -> int:
	payload = jwt.decode(token, get_settings()[0], algorithms=[JWT_ALGORITHM],
		options={"require": ["sub", "iat", "exp"]})
	subject = payload["sub"]
	if (not isinstance(subject, str) or len(subject) > 19 or not subject.isascii()
			or not subject.isdecimal() or not 1 <= int(subject) <= 9223372036854775807):
		raise jwt.InvalidTokenError("Invalid subject")
	return int(subject)