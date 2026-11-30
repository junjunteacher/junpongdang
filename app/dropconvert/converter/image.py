from __future__ import annotations

import io
from pathlib import Path

from PIL import Image, ImageOps, UnidentifiedImageError

from ..i18n import tr
from . import ConversionError
from .formats import TARGETS, is_same_format
from .naming import output_path, write_atomic

try:
    # 아이폰 사진(HEIC) 읽기. 읽기 전용판 pi-heif(LGPL)를 쓴다: pillow-heif 배포판은 압축 부품(x265) 때문에 GPL이다
    import pi_heif as pillow_heif

    pillow_heif.register_heif_opener()
except ImportError:  # HEIC만 비활성화하고 나머지는 동작
    pillow_heif = None

Image.MAX_IMAGE_PIXELS = 300_000_000


_HIGH_BIT_MODES = ("I", "F", "I;16", "I;16L", "I;16B", "I;16N")


def _to_8bit(img: Image.Image) -> Image.Image:
    """16비트·실수 흑백을 8비트로. 그냥 convert하면 255를 넘는 값이 잘려 거의 하얗게 된다."""
    import numpy as np

    arr = np.asarray(img, dtype=np.float64)
    top = 65535.0 if img.mode.startswith("I;16") else max(float(arr.max()), 1.0)
    if top <= 255:
        top = 255.0
    return Image.fromarray(np.clip(arr * (255.0 / top), 0, 255).astype(np.uint8), "L")


def _normalize(img: Image.Image, icc: bytes | None) -> Image.Image:
    if img.mode in _HIGH_BIT_MODES:
        return _to_8bit(img)  # 원래 프로필은 16비트용이라 버린다
    if img.mode in ("CMYK", "YCbCr", "LAB", "HSV"):
        out = img.convert("RGB")
        out.info.pop("icc_profile", None)  # CMYK 등 원래 색공간 프로필을 RGB에 붙이면 색이 깨진다
        return out
    if icc:
        img.info["icc_profile"] = icc
    return img


def frame_count(path: Path) -> int:
    try:
        with Image.open(path) as im:
            return getattr(im, "n_frames", 1)
    except Exception:
        return 1


def load_image(path: Path, frame: int = 0) -> Image.Image:
    """이미지를 열고 EXIF 회전 정보를 픽셀에 반영한다(메타데이터를 지워도 방향이 유지되도록).

    여러 장이 든 파일(TIFF·GIF)은 frame 번째 장을 읽고, 전체 장 수를 n_frames_original에 남긴다.
    """
    try:
        with Image.open(path) as im:
            frames = getattr(im, "n_frames", 1)
            im.seek(frame)
            icc = im.info.get("icc_profile")
            img = ImageOps.exif_transpose(im)
            img.load()
    except UnidentifiedImageError as e:
        raise ConversionError(tr("이미지를 열 수 없습니다: {name}").format(name=path.name)) from e
    except OSError as e:
        raise ConversionError(tr("이미지 파일이 손상되었거나 읽을 수 없습니다: {name}").format(name=path.name)) from e
    img = _normalize(img, icc)
    img.n_frames_original = frames  # type: ignore[attr-defined]
    return img


def has_alpha(img: Image.Image) -> bool:
    if img.mode in ("RGBA", "LA", "PA"):
        return True
    return img.mode == "P" and "transparency" in img.info


def flatten(img: Image.Image, background=(255, 255, 255)) -> Image.Image:
    """투명 영역을 흰 배경으로 채워 RGB(또는 L)로 만든다."""
    if has_alpha(img):
        rgba = img.convert("RGBA")
        base = Image.new("RGB", rgba.size, background)
        base.paste(rgba, mask=rgba.getchannel("A"))
        return base
    if img.mode in ("L", "RGB"):
        return img
    return img.convert("RGB")


def encode(img: Image.Image, fmt: str, *, quality: int = 92, icc: bytes | None = None,
           optimize: bool = True) -> bytes:
    """Pillow 포맷 이름(JPEG/PNG/WEBP/BMP)으로 메모리에 인코딩한다. 메타데이터(EXIF)는 넣지 않는다."""
    buf = io.BytesIO()
    extra = {"icc_profile": icc} if icc else {}
    if fmt == "JPEG":
        flatten(img).save(buf, "JPEG", quality=quality, optimize=optimize, progressive=True, **extra)
    elif fmt == "PNG":
        out = img if img.mode in ("1", "L", "LA", "P", "RGB", "RGBA") else img.convert("RGBA")
        out.save(buf, "PNG", optimize=optimize, **extra)
    elif fmt == "WEBP":
        out = img.convert("RGBA") if has_alpha(img) else flatten(img).convert("RGB")
        out.save(buf, "WEBP", quality=quality, method=6 if optimize else 4, **extra)
    elif fmt == "BMP":
        flatten(img).convert("RGB").save(buf, "BMP")
    else:
        raise ValueError(f"지원하지 않는 포맷: {fmt}")
    return buf.getvalue()


def convert_image(src: Path, target: str, *, quality: int = 92, out_dir: Path | None = None) -> Path:
    if target not in TARGETS:
        raise ConversionError(tr("지원하지 않는 변환 형식: {target}").format(target=target))
    if is_same_format(src, target):
        raise ConversionError(tr("{name}은(는) 이미 {fmt} 형식입니다").format(name=src.name, fmt=target.upper()))
    ext, fmt = TARGETS[target]
    img = load_image(src)
    data = encode(img, fmt, quality=quality, icc=img.info.get("icc_profile"))
    out = output_path(src, "converted", ext, out_dir)
    write_atomic(out, data)
    return out
