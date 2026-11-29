from pathlib import Path
ROOT = Path(__file__).resolve().parents[1] / "public"

def generate():
    (ROOT / "gallery").mkdir(parents=True, exist_ok=True)
    (ROOT / "images").mkdir(exist_ok=True)
    (ROOT / "images" / "card.svg").write_text('<svg xmlns="http://www.w3.org/2000/svg" width="640" height="360"><rect width="640" height="360" fill="#caddeb"/><circle cx="320" cy="180" r="80" fill="#356080"/></svg>', encoding="utf-8")
    (ROOT / "style.css").write_text('body{font-family:system-ui;margin:24px}main{display:grid;grid-template-columns:repeat(4,1fr);gap:16px}article{border:1px solid #bbb;padding:12px}img{width:100%;height:auto;aspect-ratio:16/9}a{color:#174a76}@media(max-width:900px){main{grid-template-columns:repeat(3,1fr)}}@media(max-width:600px){main{grid-template-columns:1fr}}', encoding="utf-8")
    for path, title in [(ROOT / "index.html", "Featured"), (ROOT / "gallery/index.html", "Student gallery")]:
        cards = "".join(f'<article data-card><a href="/destination.html" target="_blank" rel="noopener noreferrer"><img src="/images/card.svg" width="640" height="360" alt="Synthetic preview"><h2>Demo {i:02}</h2></a></article>' for i in range(1, 26))
        path.write_text(f'<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{title}</title><link rel="stylesheet" href="/style.css"><nav><a href="/">Featured</a> | <a href="/gallery/">Gallery</a></nav><h1>{title}</h1><main>{cards}</main></html>', encoding="utf-8")
    (ROOT / "destination.html").write_text('<!doctype html><title>Synthetic destination</title><main id="destination">Synthetic destination</main>', encoding="utf-8")

if __name__ == "__main__":
    generate()
