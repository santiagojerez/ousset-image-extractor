#!/usr/bin/env python3
"""
Extrae imágenes del catálogo PDF para los productos presentes en el pedido.

Uso:
    python extract.py --catalog <catalogo.pdf> --order <pedido.pdf> [--output <carpeta>]

Salida:
    output/
        A5033RP/
            A5033RP_1.jpg
            A5033RP_2.jpg   (si hay más de un colorway en el catálogo)
        A3201C/
            A3201C_1.jpg
        ...
"""

import argparse
import re
import sys
from pathlib import Path

import fitz  # pymupdf


# ──────────────────────────────────────────────────────────
# Helpers
# ──────────────────────────────────────────────────────────

PRODUCT_CODE_RE = re.compile(r'\b[AB]\d+[A-Z]*\b')

# Imágenes con dimensiones menores a este umbral son logos/íconos, no fotos de producto
MIN_IMAGE_SIZE = 100  # px


def extract_order_codes(order_path: Path) -> set[str]:
    """Devuelve el conjunto de códigos de producto presentes en el pedido."""
    doc = fitz.open(str(order_path))
    codes: set[str] = set()
    for page in doc:
        text = page.get_text()
        codes.update(PRODUCT_CODE_RE.findall(text))
    doc.close()
    return codes


def build_catalog_code_index(catalog_path: Path) -> dict[str, int]:
    """
    Devuelve un dict {code: page_num} con todos los códigos encontrados en el catálogo.
    Se usa para sugerir alternativas cuando un código del pedido no se encuentra exactamente.
    """
    doc = fitz.open(str(catalog_path))
    index: dict[str, int] = {}
    for page_num, page in enumerate(doc, start=1):
        for code in PRODUCT_CODE_RE.findall(page.get_text()):
            if code not in index:
                index[code] = page_num
    doc.close()
    return index


def fuzzy_find(order_code: str, catalog_index: dict[str, int]) -> list[str]:
    """
    Intenta encontrar códigos del catálogo similares a order_code.
    Estrategia: compara el segmento numérico central (primeros 4 dígitos).
    """
    num_part = re.search(r'\d{3,}', order_code)
    if not num_part:
        return []
    prefix = num_part.group()[:4]
    return [c for c in catalog_index if prefix in c and c != order_code]


def rect_h_center(rect: fitz.Rect) -> float:
    return (rect.x0 + rect.x1) / 2


def find_nearest_image(code_rect: fitz.Rect, image_rects: list[tuple]) -> tuple | None:
    """
    Dada la bbox del texto del código y una lista de (xref, rect, pix),
    devuelve el elemento cuyo centro horizontal esté más cerca del del texto.
    """
    code_cx = rect_h_center(code_rect)
    best = None
    best_dist = float("inf")
    for item in image_rects:
        _, img_rect, _ = item
        dist = abs(rect_h_center(img_rect) - code_cx)
        if dist < best_dist:
            best_dist = dist
            best = item
    return best


# ──────────────────────────────────────────────────────────
# Core extraction
# ──────────────────────────────────────────────────────────

def extract_images(catalog_path: Path, order_codes: set[str], output_dir: Path) -> None:
    doc = fitz.open(str(catalog_path))
    # tracks how many images were saved per code
    saved_count: dict[str, int] = {code: 0 for code in order_codes}

    # Build a full code→page index for fuzzy suggestions later
    catalog_index = build_catalog_code_index(catalog_path)

    for page_num, page in enumerate(doc, start=1):
        # ── 1. Find product codes on this page ──
        blocks = page.get_text("blocks")
        code_locations: list[tuple[str, fitz.Rect]] = []

        for block in blocks:
            x0, y0, x1, y1, text, *_ = block
            matches = PRODUCT_CODE_RE.findall(text)
            for code in matches:
                if code in order_codes:
                    code_locations.append((code, fitz.Rect(x0, y0, x1, y1)))

        if not code_locations:
            continue

        # ── 2. Collect product images on this page (filter out small icons) ──
        page_images: list[tuple[int, fitz.Rect, dict]] = []
        for img_info in page.get_images(full=True):
            xref = img_info[0]
            pix = doc.extract_image(xref)
            if pix["width"] < MIN_IMAGE_SIZE or pix["height"] < MIN_IMAGE_SIZE:
                continue
            rects = page.get_image_rects(xref)
            if not rects:
                continue
            page_images.append((xref, rects[0], pix))

        if not page_images:
            continue

        # ── 3. Match each code to its nearest image and save ──
        for code, code_rect in code_locations:
            match = find_nearest_image(code_rect, page_images)
            if match is None:
                continue

            _, _, pix = match
            ext = pix["ext"]  # usually "jpeg" or "png"
            ext = "jpg" if ext == "jpeg" else ext

            dest_dir = output_dir / code
            dest_dir.mkdir(parents=True, exist_ok=True)

            saved_count[code] += 1
            filename = dest_dir / f"{code}_{saved_count[code]}.{ext}"
            filename.write_bytes(pix["image"])
            print(f"  [página {page_num:3d}] {code}  →  {filename.relative_to(output_dir.parent)}")

    doc.close()

    # ── 4. Summary ──
    print("\n── Resumen ──")
    found = [c for c, n in saved_count.items() if n > 0]
    missing = [c for c, n in saved_count.items() if n == 0]
    print(f"  Productos con imagen: {len(found)}")
    for code in sorted(found):
        print(f"    ✓  {code}  ({saved_count[code]} imagen/es)")
    if missing:
        print(f"\n  Productos SIN imagen en el catálogo ({len(missing)}):")
        for code in sorted(missing):
            suggestions = fuzzy_find(code, catalog_index)
            hint = f"  →  ¿quisiste decir: {', '.join(suggestions[:3])}?" if suggestions else ""
            print(f"    ✗  {code}{hint}")


# ──────────────────────────────────────────────────────────
# CLI
# ──────────────────────────────────────────────────────────

def main() -> None:
    parser = argparse.ArgumentParser(description="Extrae fotos del catálogo para los productos del pedido.")
    parser.add_argument("--catalog", required=True, help="Ruta al PDF del catálogo")
    parser.add_argument("--order",   required=True, help="Ruta al PDF del pedido/comprobante")
    parser.add_argument("--output",  default="output", help="Carpeta de salida (default: ./output)")
    parser.add_argument(
        "--map", nargs="+", metavar="PEDIDO:CATALOGO",
        help="Mapeo manual de código del pedido al código real en el catálogo. Ej: A3176ANORAK:A3175ANORAK"
    )
    args = parser.parse_args()

    catalog_path = Path(args.catalog)
    order_path   = Path(args.order)
    output_dir   = Path(args.output)

    if not catalog_path.exists():
        sys.exit(f"ERROR: No se encontró el catálogo: {catalog_path}")
    if not order_path.exists():
        sys.exit(f"ERROR: No se encontró el pedido: {order_path}")

    print(f"Catálogo : {catalog_path}")
    print(f"Pedido   : {order_path}")
    print(f"Salida   : {output_dir}\n")

    order_codes = extract_order_codes(order_path)

    # Apply manual code remappings
    code_aliases: dict[str, str] = {}  # alias (pedido) → real (catálogo)
    if args.map:
        for mapping in args.map:
            if ":" not in mapping:
                sys.exit(f"ERROR: formato de --map inválido: '{mapping}'. Usar PEDIDO:CATALOGO")
            alias, real = mapping.split(":", 1)
            code_aliases[alias] = real
            # replace alias with real code in the search set
            if alias in order_codes:
                order_codes.discard(alias)
                order_codes.add(real)
                print(f"  Mapeo manual: {alias} → {real}")

    print(f"Códigos en el pedido ({len(order_codes)}): {', '.join(sorted(order_codes))}\n")

    output_dir.mkdir(parents=True, exist_ok=True)
    extract_images(catalog_path, order_codes, output_dir)

    # Rename output folders back to original order codes for clarity
    for alias, real in code_aliases.items():
        real_dir = output_dir / real
        alias_dir = output_dir / alias
        if real_dir.exists() and not alias_dir.exists():
            real_dir.rename(alias_dir)
            print(f"\n  Carpeta renombrada: {real} → {alias}")


if __name__ == "__main__":
    main()
