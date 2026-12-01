"""SP-08 공개 정적 카드의 안전한 HTML 생성 실험."""

from __future__ import annotations

import argparse
import html
import re
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit


HASHED_IMAGE = re.compile(r"[0-9a-f]{64}\.webp\Z")


@dataclass(frozen=True)
class Card:
    name: str
    url: str
    owner: str
    description: str = ""
    origin: str = "수강생"
    image: str = "static/default.svg"


def safe_external_url(url: str) -> tuple[str, str]:
    """직접 링크의 최소 출력 검증. 등록·접속 검사는 SP-06/07 대상이다."""
    if not isinstance(url, str) or not url or any(ord(ch) <= 32 or ord(ch) == 127 for ch in url):
        raise ValueError("잘못된 링크 공백 또는 제어 문자")
    if "\\" in url:
        raise ValueError("브라우저 URL 해석이 다른 역슬래시")
    try:
        parsed = urlsplit(url)
        if (parsed.scheme not in {"http", "https"} or not parsed.hostname
                or parsed.username is not None or parsed.password is not None
                or not parsed.netloc or parsed.port == 0):
            raise ValueError("허용되지 않은 외부 링크")
        if any(ch in parsed.netloc for ch in ('"', "'", "<", ">", "@", "#")):
            raise ValueError("잘못된 링크 속성")
        hostname = parsed.hostname
        hostname.encode("idna")
    except (ValueError, UnicodeError) as exc:
        raise ValueError("허용되지 않은 외부 링크") from exc
    return url, hostname


def card_html(card: Card) -> str:
    href, hostname = safe_external_url(card.url)
    image = card.image if (card.image == "static/default.svg" or HASHED_IMAGE.fullmatch(card.image)) else None
    if image is None:
        raise ValueError("이미지 경로는 생성된 불변 키만 허용")
    if image != "static/default.svg":
        image = f"generated/{image}"
    desc = f'<p class="description">{html.escape(card.description)}</p>' if card.description else ""
    return (
        '<article class="card" data-card>'
        f'<a class="card-link" href="{html.escape(href, quote=True)}" '
        'target="_blank" rel="noopener noreferrer" data-work-link>'
        f'<img src="{image}" width="640" height="360" '
        f'alt="{html.escape(card.name, quote=True)} 미리보기" loading="lazy">'
        f'<div class="card-body"><span class="origin">{html.escape(card.origin)}</span>'
        f'<h2>{html.escape(card.name)}</h2>{desc}'
        f'<p class="meta">{html.escape(card.owner)} · {html.escape(hostname)}</p>'
        '</div></a>'
        f'<button type="button" class="report-button" data-report-title="{html.escape(card.name, quote=True)}" '
        f'aria-label="{html.escape(card.name + " 신고 안내", quote=True)}" '
        'aria-haspopup="dialog" aria-controls="info-dialog">신고 안내</button></article>'
    )


def page_html(cards: list[Card], *, state: str = "ready") -> str:
    messages = {"empty": "등록된 작품이 없습니다.", "pending": "새 작품 반영을 기다리고 있습니다.",
                "error": "목록을 표시할 수 없습니다. 잠시 후 다시 확인해 주세요."}
    if state not in {"ready", *messages}:
        raise ValueError("알 수 없는 공개 상태")
    card_list = "\n".join(card_html(card) for card in cards) if state == "ready" else ""
    message = f'<p role="status" class="status">{messages[state]}</p>' if state != "ready" else ""
    return f'''<!doctype html>
<html lang="ko">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>코디갤러리 — 합성 카드</title>
  <link rel="stylesheet" href="static/cards.css">
  <script defer src="static/theme.js"></script>
  <script defer src="static/dialog.js"></script>
</head>
<body>
  <header class="topbar"><a class="brand" href="sample_cards.html">코디갤러리</a>
    <nav aria-label="공개 작품"><a href="sample_cards.html" aria-current="page">추천</a>
      <a href="#samples">수강생 작품</a></nav>
    <button type="button" id="theme-toggle" aria-label="테마 변경">테마 변경</button>
    <button type="button" id="submit-info" aria-haspopup="dialog" aria-controls="info-dialog">등록 안내</button>
  </header>
  <main id="samples"><h1>작품 둘러보기</h1>{message}
    <div class="cards" id="cards">{card_list}</div>
  </main>
  <dialog id="info-dialog" aria-labelledby="dialog-title" aria-describedby="dialog-description">
    <h2 id="dialog-title">안내</h2>
    <p id="dialog-description"></p>
    <form method="dialog"><button type="submit" id="dialog-close">닫기</button></form>
  </dialog>
  <footer>합성 데이터만 사용하는 SP-08 기술 검증 화면</footer>
</body>
</html>
'''


def fixtures() -> list[Card]:
    return [
        Card("샘플 포트폴리오", "https://example.invalid/portfolio", "학습자 A"),
        Card('샘플 <script>alert("XSS")</script>', "https://demo.invalid/?a=1&b=2", "학습자 <B>",
             "", "추천"),
        Card("아주 긴 작품 이름 " + "긴이름" * 50, "http://sample.invalid/", "학습자 C", "길고 긴 소개 " * 30),
        Card("소개가 없는 작품", "https://gallery.invalid/", "학습자 D"),
    ]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--directory", type=Path, default=Path(__file__).resolve().parent)
    args = parser.parse_args()
    for name, cards, state in (
        ("sample_cards.html", fixtures(), "ready"),
        ("sample_empty.html", [], "empty"),
        ("sample_pending.html", [], "pending"),
        ("sample_error.html", [], "error"),
    ):
        (args.directory / name).write_text(page_html(cards, state=state), encoding="utf-8")


if __name__ == "__main__":
    main()
