#!/usr/bin/env python3
"""Gera os ícones PNG e favicon do MedHeldt sem distorção de proporção."""

from __future__ import annotations

import argparse
from pathlib import Path
from PIL import Image, ImageChops


def find_artwork_box(img: Image.Image) -> tuple[int, int, int, int]:
    """Localiza a caixa delimitadora da arte sobre fundo branco."""
    rgb = img.convert("RGB")
    bg = Image.new("RGB", rgb.size, (255, 255, 255))
    diff = ImageChops.difference(rgb, bg).convert("L")
    mask = diff.point(lambda p: 255 if p > 18 else 0)
    bbox = mask.getbbox()
    if not bbox:
        return (0, 0, rgb.width, rgb.height)
    pad = 8
    return (
        max(0, bbox[0] - pad),
        max(0, bbox[1] - pad),
        min(rgb.width, bbox[2] + pad),
        min(rgb.height, bbox[3] + pad),
    )


def render_square(
    artwork: Image.Image,
    size: int,
    fill_ratio: float,
    bg_color: tuple[int, int, int] = (255, 255, 255),
) -> Image.Image:
    """Centraliza a arte em um quadrado preservando a proporção original."""
    target_max = max(1, int(round(size * fill_ratio)))
    aw, ah = artwork.size
    scale = min(target_max / aw, target_max / ah)
    nw = max(1, int(round(aw * scale)))
    nh = max(1, int(round(ah * scale)))
    resized = artwork.resize((nw, nh), Image.Resampling.LANCZOS)
    canvas = Image.new("RGB", (size, size), bg_color)
    offset = ((size - nw) // 2, (size - nh) // 2)
    canvas.paste(resized, offset)
    return canvas


def main() -> int:
    parser = argparse.ArgumentParser(description="Gera ícones PNG e favicon do MedHeldt.")
    parser.add_argument(
        "--origem",
        default="assets/Medhelt_Icon.jpg",
        help="Caminho da imagem de origem relativa à raiz do repositório.",
    )
    args = parser.parse_args()

    repo_root = Path(__file__).resolve().parent.parent
    src_path = (repo_root / args.origem).resolve()
    if not src_path.is_file():
        raise FileNotFoundError(f"Imagem de origem não encontrada: {src_path}")

    icons_dir = repo_root / "icons"
    icons_dir.mkdir(parents=True, exist_ok=True)

    with Image.open(src_path) as raw:
        rgb = raw.convert("RGB")
        box = find_artwork_box(rgb)
        artwork = rgb.crop(box)

        specs = [
            (icons_dir / "icon-192.png", 192, 0.92),
            (icons_dir / "icon-512.png", 512, 0.92),
            (icons_dir / "icon-512-maskable.png", 512, 0.72),
            (icons_dir / "apple-touch-icon.png", 180, 0.92),
            (icons_dir / "favicon-32.png", 32, 0.96),
        ]
        for out_path, size, ratio in specs:
            rendered = render_square(artwork, size, ratio)
            rendered.save(out_path, format="PNG", optimize=True)
            print(f"Gerado: {out_path.relative_to(repo_root)} ({size}x{size}, modo={rendered.mode})")

        ico_master = render_square(artwork, 256, 0.96)
        ico_path = repo_root / "favicon.ico"
        ico_master.save(
            ico_path,
            format="ICO",
            sizes=[(16, 16), (32, 32), (48, 48)],
        )
        print(f"Gerado: {ico_path.relative_to(repo_root)} (16x16, 32x32, 48x48)")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
