"""네트워크·실제 학생 데이터 없이 SP-08 업로드·출력 경계를 검증한다."""

import html.parser
import io
import os
import struct
import sys
import tempfile
import unittest
import zlib
from pathlib import Path

from PIL import Image, PngImagePlugin


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from image_state import DEFAULT_IMAGE, ImageReference, published_reference
from process_image import MAX_UPLOAD_BYTES, InvalidImage, process_image, save_object
from render_cards import Card, card_html, fixtures, page_html, safe_external_url


def image_bytes(format_name="PNG", *, size=(40, 30), **kwargs):
    image = Image.new("RGB", size, (30, 100, 180))
    stream = io.BytesIO()
    image.save(stream, format=format_name, **kwargs)
    return stream.getvalue()


def png_large_header(width, height):
    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data))

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IEND", b"")


class AttributeCollector(html.parser.HTMLParser):
    def __init__(self):
        super().__init__()
        self.tags = []

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))


class ImageTests(unittest.TestCase):
    def test_supported_formats_are_reencoded_without_source_metadata(self):
        metadata = PngImagePlugin.PngInfo()
        metadata.add_text("secret", "TEST_METADATA_SHOULD_NOT_SHIP")
        variants = [
            (image_bytes("JPEG"), "site.jpeg"),
            (image_bytes("PNG", pnginfo=metadata), "site.png"),
            (image_bytes("WEBP"), "site.webp"),
        ]
        for data, filename in variants:
            with self.subTest(filename=filename):
                processed = process_image(data, filename)
                self.assertLess(len(processed.content), MAX_UPLOAD_BYTES)
                self.assertNotIn(b"TEST_METADATA_SHOULD_NOT_SHIP", processed.content)
                with Image.open(io.BytesIO(processed.content)) as decoded:
                    self.assertEqual((decoded.format, decoded.size), ("WEBP", (640, 360)))
                    self.assertFalse(decoded.getexif())

    def test_exact_five_decimal_mb_and_one_byte_over(self):
        original = image_bytes("PNG")
        self.assertLess(len(original), MAX_UPLOAD_BYTES)
        exact = original + b"X" * (MAX_UPLOAD_BYTES - len(original))
        self.assertEqual(process_image(exact, "edge.png").source_bytes, MAX_UPLOAD_BYTES)
        with self.assertRaises(InvalidImage):
            process_image(exact + b"X", "edge.png")

    def test_reject_empty_invalid_corrupt_and_extension_spoofing(self):
        png = image_bytes("PNG")
        samples = [(b"", "x.png"), (b"not-an-image", "x.png"),
                   (png, "x.jpg"), (png[:-25], "x.png"), (png, "x.svg"),
                   (png, "../x.png"), (png, r"dir\x.png"), (png, "C:x.png"),
                   (png, "x.png\n")]
        for payload, filename in samples:
            with self.subTest(filename=filename, payload_length=len(payload)):
                with self.assertRaises(InvalidImage):
                    process_image(payload, filename)

    def test_reject_more_than_16mp_even_small_encoded_header(self):
        with self.assertRaises(InvalidImage):
            process_image(png_large_header(5000, 4000), "huge.png")

    def test_transparency_and_quality_dimensions(self):
        src = io.BytesIO()
        Image.new("RGBA", (20, 20), (1, 2, 3, 0)).save(src, format="PNG")
        for size in [(640, 360), (960, 540)]:
            for quality in (70, 85):
                with self.subTest(size=size, quality=quality):
                    processed = process_image(src.getvalue(), "transparent.png", size=size, quality=quality)
                    with Image.open(io.BytesIO(processed.content)) as decoded:
                        self.assertEqual(decoded.size, size)
                        self.assertEqual(decoded.mode, "RGB")
                        self.assertTrue(all(channel >= 245 for channel in decoded.getpixel((0, 0))))
        with self.assertRaises(ValueError):
            process_image(src.getvalue(), "x.png", size=(10000, 10000))

    def test_save_uses_hash_only_and_failed_conversion_preserves_previous_file(self):
        processed = process_image(image_bytes("PNG"), "original.png")
        with tempfile.TemporaryDirectory() as base:
            directory = Path(base) / "generated"
            target = save_object(processed, directory)
            self.assertEqual(target.name, processed.object_key)
            self.assertEqual(target.read_bytes(), processed.content)
            with self.assertRaises(InvalidImage):
                process_image(b"bad", "second.png")
            self.assertEqual(target.read_bytes(), processed.content)
            self.assertEqual(len(list(directory.iterdir())), 1)


class ReferenceTests(unittest.TestCase):
    def setUp(self):
        self.key_a = "a" * 64 + ".webp"
        self.key_b = "b" * 64 + ".webp"

    def test_default_upload_capture_priority_and_stale_task(self):
        blank = ImageReference()
        self.assertEqual(published_reference(blank, blank), DEFAULT_IMAGE)
        captured = blank.capture(self.key_a, expected_revision=0)
        self.assertEqual(captured.kind, "capture")
        uploaded = captured.upload(self.key_b)
        self.assertEqual(uploaded.capture(self.key_a, expected_revision=1), uploaded)
        self.assertEqual(uploaded.capture(self.key_a, expected_revision=uploaded.revision), uploaded)
        self.assertEqual(published_reference(uploaded, uploaded), self.key_b)

    def test_replace_remove_delete_old_backup_fail_closed(self):
        first = ImageReference().upload(self.key_a)
        replaced = first.upload(self.key_b)
        self.assertIsNone(published_reference(first, replaced))
        removed = replaced.remove()
        self.assertEqual(published_reference(removed, removed), DEFAULT_IMAGE)
        deleted = removed.delete()
        self.assertIsNone(published_reference(removed, deleted))
        self.assertIsNone(published_reference(first, deleted))
        with self.assertRaises(ValueError):
            deleted.upload(self.key_a)
        with self.assertRaises(ValueError):
            deleted.remove()

    def test_reject_capture_path_and_invalid_object_key(self):
        blank = ImageReference()
        with self.assertRaises(ValueError):
            blank.capture("../../x.svg", expected_revision=0)
        with self.assertRaises(ValueError):
            blank.upload("x" * 64 + ".webp")


class CardTests(unittest.TestCase):
    def test_escapes_untrusted_content_and_link_attributes(self):
        value = '" onmouseover="alert(1)'
        markup = card_html(Card('<script>alert(1)</script>', 'https://example.invalid/?q="&x=1',
                                '<img src=x onerror=alert(1)>', value))
        parsed = AttributeCollector()
        parsed.feed(markup)
        self.assertFalse(any(tag in ("script", "iframe") for tag, _ in parsed.tags))
        self.assertFalse(any(any(key.startswith("on") for key in attrs) for _, attrs in parsed.tags))
        self.assertIn("&lt;script&gt;", markup)
        self.assertIn("&lt;img", markup)
        anchor = next(attrs for tag, attrs in parsed.tags if tag == "a")
        self.assertEqual(anchor["target"], "_blank")
        self.assertEqual(set(anchor["rel"].split()), {"noopener", "noreferrer"})
        self.assertEqual(anchor["href"], 'https://example.invalid/?q="&x=1')

    def test_reject_unsafe_schemes_credentials_and_paths(self):
        bad_urls = ["javascript:alert(1)", "data:text/html,test", "//evil.invalid/",
                    "https://user:pass@host.invalid/", "https://test.invalid\\@other.invalid/",
                    "https://host.invalid/\nmalicious", "http://host.invalid:0/", "https:///nohost"]
        for url in bad_urls:
            with self.subTest(url=url), self.assertRaises(ValueError):
                safe_external_url(url)
        with self.assertRaises(ValueError):
            card_html(Card("bad", "https://example.invalid/", "owner", image="../../secret"))

    def test_optional_description_and_empty_pending_error_status(self):
        self.assertNotIn('class="description"', card_html(Card("소개 없음", "https://demo.invalid/", "사람")))
        self.assertEqual(page_html(fixtures()).count('class="card"'), 4)
        for state, message in (("empty", "등록된 작품"), ("pending", "반영을 기다리고"),
                               ("error", "표시할 수 없습니다")):
            with self.subTest(state=state):
                markup = page_html([], state=state)
                self.assertIn('role="status"', markup)
                self.assertIn(message, markup)
                self.assertNotIn('class="card"', markup)

    def test_report_dialog_label_cannot_inject_html(self):
        markup = card_html(Card('작품" onfocus="alert(1)', "https://example.invalid/", "A"))
        parsed = AttributeCollector()
        parsed.feed(markup)
        button = next(attrs for tag, attrs in parsed.tags if tag == "button")
        self.assertEqual(button["data-report-title"], '작품" onfocus="alert(1)')
        self.assertEqual(button["aria-label"], '작품" onfocus="alert(1) 신고 안내')
        self.assertEqual(button["aria-controls"], "info-dialog")
        self.assertFalse(any(key.startswith("on") for key in button))

    def test_dialog_has_label_description_and_native_close(self):
        markup = page_html(fixtures())
        parsed = AttributeCollector()
        parsed.feed(markup)
        dialog = next(attrs for tag, attrs in parsed.tags if tag == "dialog")
        self.assertEqual(dialog["aria-labelledby"], "dialog-title")
        self.assertEqual(dialog["aria-describedby"], "dialog-description")
        self.assertIn('method="dialog"', markup)
        self.assertIn('src="static/dialog.js"', markup)


if __name__ == "__main__":
    unittest.main()
