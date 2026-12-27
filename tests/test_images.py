import pytest

from linguagacha.images import build_upload_filename, sniff_image_extension

PNG = b"\x89PNG\r\n\x1a\nrest"
JPEG = b"\xff\xd8\xffrest"
WEBP = b"RIFF\x00\x00\x00\x00WEBPrest"
BMP = b"BMrest"
GIF = b"GIF89arest"
AVIF = b"\x00\x00\x00\x1cftypavifrest"


@pytest.mark.parametrize(
    ("data", "expected"),
    [
        (PNG, "png"),
        (JPEG, "jpg"),
        (WEBP, "webp"),
        (BMP, "bmp"),
        (GIF, "gif"),
        (AVIF, "avif"),
        (b"plain text", None),
    ],
)
def test_sniff_image_extension(data, expected):
    assert sniff_image_extension(data) == expected


def test_build_upload_filename_keeps_matching_original_name():
    assert build_upload_filename(1, "漫画.jpg", JPEG) == "漫画.jpg"
    assert build_upload_filename(1, "page.jpeg", JPEG) == "page.jpeg"
    assert build_upload_filename(1, "scan.PNG", PNG) == "scan.PNG"


def test_build_upload_filename_repairs_missing_or_mismatched_suffix():
    assert build_upload_filename(1, "photo", JPEG) == "image-1.jpg"
    assert build_upload_filename(2, "photo.png", JPEG) == "image-2.jpg"
    assert build_upload_filename(3, "drawing", WEBP) == "image-3.webp"


def test_build_upload_filename_rejects_unknown_content():
    with pytest.raises(ValueError):
        build_upload_filename(1, "file.jpg", b"not an image")
