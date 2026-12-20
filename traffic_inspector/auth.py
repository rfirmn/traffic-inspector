"""Local operator credentials and sessions for the single web process."""

from argparse import ArgumentParser
from collections import deque
from dataclasses import dataclass
from getpass import getpass
from hashlib import scrypt
import json
import os
from pathlib import Path
from secrets import compare_digest, token_bytes, token_urlsafe
from tempfile import NamedTemporaryFile
from threading import Lock
from time import monotonic


SESSION_SECONDS = 8 * 60 * 60
LOGIN_SECONDS = 10 * 60
MAX_LOGIN_ATTEMPTS = 8
LOGIN_WINDOW_SECONDS = 60
MAX_PASSWORD_LENGTH = 256


def password_key(password: str, salt: bytes) -> bytes:
    return scrypt(password.encode(), salt=salt, n=2**15, r=8, p=3, dklen=32, maxmem=64 * 1024**2)


@dataclass(frozen=True, slots=True)
class Credentials:
    username: str
    salt: bytes
    key: bytes

    @classmethod
    def read(cls, path: Path):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            credentials = cls(data["username"], bytes.fromhex(data["salt"]), bytes.fromhex(data["scrypt_v1"]))
        except FileNotFoundError:
            return None
        except (OSError, KeyError, TypeError, ValueError) as error:
            raise ValueError("Konfigurasi akun tidak dapat dibaca.") from error
        if (
            not isinstance(credentials.username, str)
            or not 1 <= len(credentials.username) <= 150
            or len(credentials.salt) != 16
            or len(credentials.key) != 32
        ):
            raise ValueError("Format konfigurasi akun tidak valid.")
        return credentials

    def verify(self, username: str, password: str) -> bool:
        correct_password = compare_digest(password_key(password, self.salt), self.key)
        correct_user = compare_digest(username.encode(), self.username.encode())
        return correct_user and correct_password


@dataclass(frozen=True, slots=True)
class Session:
    username: str
    csrf_token: str
    expires_at: float


class OperatorAuth:
    def __init__(self, credentials: Credentials | None):
        self.credentials = credentials
        self._sessions: dict[str, Session] = {}
        self._attempts: deque[float] = deque()
        self._lock = Lock()
        self._verify_lock = Lock()

    def sign_in(self, username: str, password: str) -> tuple[str, Session] | None:
        if self.credentials is None:
            return None
        now = monotonic()
        with self._lock:
            while self._attempts and now - self._attempts[0] >= LOGIN_WINDOW_SECONDS:
                self._attempts.popleft()
            if len(self._attempts) >= MAX_LOGIN_ATTEMPTS:
                raise LoginBusy
            self._attempts.append(now)
        if not self._verify_lock.acquire(blocking=False):
            raise LoginBusy
        try:
            if not self.credentials.verify(username, password):
                return None
        finally:
            self._verify_lock.release()
        token = token_urlsafe(32)
        session = Session(self.credentials.username, token_urlsafe(32), now + SESSION_SECONDS)
        with self._lock:
            expired_tokens = [key for key, current in self._sessions.items() if current.expires_at <= now]
            for key in expired_tokens:
                del self._sessions[key]
            self._sessions[token] = session
        return token, session

    def session(self, token: str) -> Session | None:
        with self._lock:
            session = self._sessions.get(token)
            if session is not None and session.expires_at <= monotonic():
                del self._sessions[token]
                return None
            return session

    def sign_out(self, token: str) -> None:
        with self._lock:
            self._sessions.pop(token, None)


class LoginBusy(Exception):
    pass


def matching_token(expected: str, supplied: str) -> bool:
    return bool(expected and supplied and supplied.isascii() and compare_digest(expected.encode(), supplied.encode()))


def write_credentials(path: Path, username: str, password: str, replace: bool = False) -> None:
    salt = token_bytes(16)
    data = {"username": username, "salt": salt.hex(), "scrypt_v1": password_key(password, salt).hex()}
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, mode="w", encoding="utf-8", delete=False) as output:
        temporary = Path(output.name)
        try:
            json.dump(data, output, ensure_ascii=False)
            output.write("\n")
            output.close()
            if replace:
                os.replace(temporary, path)
            else:
                os.link(temporary, path)
        finally:
            temporary.unlink(missing_ok=True)


def credentials_path(runtime_dir: Path) -> Path:
    return Path(os.environ.get("TRAFFIC_AUTH_FILE") or runtime_dir / "auth.json")


def main() -> None:
    from .settings import Settings

    parser = ArgumentParser(description="Siapkan akun operator Traffic Inspector.")
    parser.add_argument("--username", help="Nama pengguna operator")
    parser.add_argument("--file", type=Path, help="Lokasi file akun")
    parser.add_argument("--replace", action="store_true", help="Ganti akun atau kata sandi yang sudah ada")
    args = parser.parse_args()
    path = args.file or credentials_path(Settings.from_env().runtime_dir)
    if path.exists() and not args.replace:
        parser.error("Akun sudah ada. Gunakan --replace untuk mengganti akun.")
    username = (args.username if args.username is not None else input("Nama pengguna: ")).strip()
    if not 1 <= len(username) <= 150:
        parser.error("Nama pengguna harus berisi 1–150 karakter.")
    password = getpass("Kata sandi: ")
    if not 12 <= len(password) <= MAX_PASSWORD_LENGTH:
        parser.error("Kata sandi harus berisi 12–256 karakter.")
    if password != getpass("Ulangi kata sandi: "):
        parser.error("Konfirmasi kata sandi tidak cocok.")
    try:
        write_credentials(path, username, password, replace=args.replace)
    except OSError as error:
        parser.error(f"File akun tidak dapat disimpan: {error}")
    print(f"Akun disiapkan di {path}. Mulai ulang layanan web jika sedang berjalan.")


if __name__ == "__main__":
    main()
