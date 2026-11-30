"""화질 유사도(SSIM) 계산.

scikit-image 같은 무거운 의존성 없이 numpy만으로 계산한다.
큰 이미지는 축소하면 압축 손상이 가려지므로, 축소하지 않고 원본 해상도의
타일 몇 개를 골고루 뽑아 계산한다.
"""
from __future__ import annotations

import numpy as np
from PIL import Image

_WIN = 7
_C1 = (0.01 * 255) ** 2
_C2 = (0.03 * 255) ** 2
_FULL_PIXELS_LIMIT = 4_000_000
_TILE = 512
_GRID = 3


def _box_mean(x: np.ndarray, k: int = _WIN) -> np.ndarray:
    s = np.cumsum(np.cumsum(x, axis=0), axis=1)
    s = np.pad(s, ((1, 0), (1, 0)))
    return (s[k:, k:] - s[:-k, k:] - s[k:, :-k] + s[:-k, :-k]) / (k * k)


def _ssim_channel(a: np.ndarray, b: np.ndarray) -> float:
    if a.shape[0] < _WIN or a.shape[1] < _WIN:
        return 1.0 if np.array_equal(a, b) else float(1.0 - np.abs(a - b).mean() / 255)
    mu_a, mu_b = _box_mean(a), _box_mean(b)
    var_a = _box_mean(a * a) - mu_a * mu_a
    var_b = _box_mean(b * b) - mu_b * mu_b
    cov = _box_mean(a * b) - mu_a * mu_b
    num = (2 * mu_a * mu_b + _C1) * (2 * cov + _C2)
    den = (mu_a * mu_a + mu_b * mu_b + _C1) * (var_a + var_b + _C2)
    return float((num / den).mean())


def _has_alpha(im: Image.Image) -> bool:
    return im.mode in ("RGBA", "LA", "PA") or "transparency" in im.info


def _planes(im: Image.Image, alpha: bool) -> list[Image.Image]:
    """비교할 평면들: 밝기(Y, 원본 해상도), 색차(Cb/Cr, 절반 해상도), 필요 시 알파.

    사람 눈은 밝기 변화에 민감하고 색 해상도에는 둔감하다. JPEG/WEBP도 같은 원리로
    색을 줄여 저장하므로, RGB 채널별로 비교하면 눈에 안 보이는 차이까지 손상으로 잡힌다.
    """
    rgba = im.convert("RGBA")
    rgb = Image.new("RGB", rgba.size, (255, 255, 255))
    rgb.paste(rgba, mask=rgba.getchannel("A"))
    y, cb, cr = rgb.convert("YCbCr").split()
    half = (max(1, rgb.width // 2), max(1, rgb.height // 2))
    planes = [y, cb.resize(half, Image.BOX), cr.resize(half, Image.BOX)]
    if alpha:
        planes.append(rgba.getchannel("A"))
    return planes


def _regions(w: int, h: int) -> list[tuple[int, int, int, int]]:
    if w * h <= _FULL_PIXELS_LIMIT or w < _TILE or h < _TILE:
        return [(0, 0, w, h)]
    boxes = []
    for gy in range(_GRID):
        for gx in range(_GRID):
            x = round((w - _TILE) * gx / (_GRID - 1))
            y = round((h - _TILE) * gy / (_GRID - 1))
            boxes.append((x, y, x + _TILE, y + _TILE))
    return boxes


def _plane_ssim(a: Image.Image, b: Image.Image) -> float:
    scores = []
    for box in _regions(*a.size):
        scores.append(_ssim_channel(np.asarray(a.crop(box), dtype=np.float64),
                                    np.asarray(b.crop(box), dtype=np.float64)))
    return float(np.mean(scores))


def similarity(reference: Image.Image, candidate: Image.Image) -> float:
    """두 이미지의 화질 유사도(SSIM, 1.0 = 동일).

    밝기·색차·알파 평면을 각각 비교해 가장 나쁜 값을 돌려준다(보수적).
    """
    if reference.size != candidate.size:
        raise ValueError("이미지 크기가 달라 비교할 수 없습니다")
    alpha = _has_alpha(reference) or _has_alpha(candidate)
    pairs = zip(_planes(reference, alpha), _planes(candidate, alpha))
    return min(_plane_ssim(a, b) for a, b in pairs)
