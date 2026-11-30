"""SP-06a: 네트워크 연결 없는 URL 후보 구문·동일성 실험."""

from dataclasses import dataclass
import ipaddress
import re
import unicodedata
from urllib.parse import urlsplit, urlunsplit


MAX_URL_LENGTH = 2048  # 사용자 정책 확정 전 시험용 한도
HOST_LABEL = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\Z")
PERCENT_ERROR = re.compile(r"%(?![0-9a-fA-F]{2})")


@dataclass(frozen=True)
class UrlCandidate:
    navigation_url: str
    identity_key: str
    host: str


def normalize_url(raw_url: str) -> UrlCandidate:
    """브라우저 이동 URL을 보존하고 별도 비교키를 생성한다.

    실제 네트워크 주소 결정/redirect/연결 대상 검사는 SP-07의 몫이다.
    IDN 원문과 IP literal·비표준 포트는 정책 미확정으로 현재 보수적으로 거부한다.
    """
    if (not isinstance(raw_url, str) or not raw_url or len(raw_url) > MAX_URL_LENGTH
            or any(ord(ch) <= 32 or ord(ch) == 127 or ch == "\\"
                   or unicodedata.category(ch) in {"Cf", "Cc", "Cs"} for ch in raw_url)
            or PERCENT_ERROR.search(raw_url)):
        raise ValueError("invalid URL characters or length")

    try:
        parts = urlsplit(raw_url)
        host = parts.hostname
        port = parts.port
    except ValueError as exc:
        raise ValueError("invalid URL authority") from exc

    if (parts.scheme not in {"http", "https"} or not parts.netloc or not host
            or parts.username is not None or parts.password is not None
            or parts.netloc.endswith(":")):
        raise ValueError("URL must be public HTTP(S) without userinfo")

    labels = host.split(".")
    if (len(host) > 253 or len(labels) < 2 or any(not HOST_LABEL.fullmatch(label)
                                                  for label in labels)
            or labels[-1].isdigit()
            or labels[-1] in {"local", "localhost", "internal"}):
        raise ValueError("ambiguous or unsupported DNS hostname")

    for label in labels:
        if label.startswith("xn--"):
            try:
                decoded = label.encode("ascii").decode("idna")
                if decoded.encode("idna").decode("ascii").lower() != label:
                    raise ValueError("invalid IDNA label")
            except UnicodeError as exc:
                raise ValueError("invalid IDNA label") from exc

    try:
        ipaddress.ip_address(host)
    except ValueError:
        pass
    else:
        raise ValueError("IP literal requires separate SP-07 policy")

    allowed_port = 80 if parts.scheme == "http" else 443
    if port is not None and port != allowed_port:
        raise ValueError("non-default port requires policy decision")

    # 쿼리 순서·기능 파라미터·해시 라우팅·경로 대소문자는 별도 정책 전까지 그대로 보존한다.
    key = urlunsplit((parts.scheme, host, parts.path or "/", parts.query, parts.fragment))
    return UrlCandidate(navigation_url=raw_url, identity_key=key, host=host)
