import argparse
import glob
import os
import sys
from dataclasses import dataclass

import fitz  # PyMuPDF


# =========================
# CONFIG
# =========================
MIPGOST_FONT = r"C:\Users\Пользователь\AppData\Local\Microsoft\Windows\Fonts\Mipgost.ttf"

font = fitz.Font(fontfile=MIPGOST_FONT)

@dataclass(frozen=True)
class PageSpec:
    pages_1_based: set[int] | None


def _parse_pages(pages: str | None, page_count: int) -> PageSpec:
    if not pages:
        return PageSpec(None)

    result = set()
    for part in pages.split(","):
        part = part.strip()
        if "-" in part:
            a, b = map(int, part.split("-"))
            for n in range(min(a, b), max(a, b) + 1):
                if 1 <= n <= page_count:
                    result.add(n)
        else:
            n = int(part)
            if 1 <= n <= page_count:
                result.add(n)

    return PageSpec(result)


def _auto_input_pdf() -> str:
    files = sorted(glob.glob("*.pdf"))
    if not files:
        raise FileNotFoundError("В текущей папке нет PDF.")
    return files[0]


def _fit_fontsize(rect, text, font, max_size=50, min_size=4):
    """
    Подбираем максимальный размер шрифта чтобы текст поместился.
    """
    for size in range(max_size, min_size - 1, -1):
        text_width = font.text_length(text, size)
        text_height = size

        if text_width <= rect.width and text_height <= rect.height * 1.2:
            return size

    return min_size


def replace_text_in_pdf(
    input_path: str,
    output_path: str,
    old: str,
    new: str,
    pages: PageSpec,
    expand: float,
    dry_run: bool,
):
    if not os.path.exists(MIPGOST_FONT):
        raise FileNotFoundError(f"Не найден шрифт Mipgost: {MIPGOST_FONT}")

    doc = fitz.open(input_path)
    mip_font = fitz.Font(fontfile=MIPGOST_FONT)
    try:
        total_replaced = 0

        for page_idx in range(doc.page_count):
            page_no = page_idx + 1

            if pages.pages_1_based is not None and page_no not in pages.pages_1_based:
                continue

            page = doc.load_page(page_idx)
            rects = page.search_for(old)

            if not rects:
                continue

            for r in rects:
                rr = fitz.Rect(
                    r.x0 - expand,
                    r.y0 - expand,
                    r.x1 + expand,
                    r.y1 + expand
                )
                page.add_redact_annot(rr, fill=(1, 1, 1))

            if not dry_run:
                page.apply_redactions()

                for r in rects:
                    rr = fitz.Rect(
                        r.x0 - expand,
                        r.y0 - expand,
                        r.x1 + expand,
                        r.y1 + expand
                    )

                    fitted_size = _fit_fontsize(rr, new, mip_font)

                    # координата вставки = левый нижний угол с микро-смещением
                    insert_point = fitz.Point(rr.x0, rr.y1 - 1)

                    page.insert_text(
                        insert_point,
                        new,
                        fontname="cyrfont",
                        fontfile=MIPGOST_FONT,
                        fontsize=fitted_size,
                        color=(0, 0, 0),
                    )

            total_replaced += len(rects)

        if not dry_run:
            doc.save(output_path, garbage=4, deflate=True)

        return total_replaced

    finally:
        doc.close()


def main():
    parser = argparse.ArgumentParser(description="Замена текста в PDF шрифтом Mipgost")
    parser.add_argument("--input", "-i", help="Входной PDF")
    parser.add_argument("--output", "-o", default="output.pdf", help="Выходной PDF")
    parser.add_argument("--old", required=True, help="Старый текст")
    parser.add_argument("--new", required=True, help="Новый текст")
    parser.add_argument("--pages", help="Страницы: 1-3,5")
    parser.add_argument("--expand", type=float, default=0.8, help="Запас вокруг текста")
    parser.add_argument("--dry-run", action="store_true")

    args = parser.parse_args()

    input_path = args.input or _auto_input_pdf()
    if not os.path.exists(input_path):
        print(f"Не найден файл {input_path}")
        return 1

    doc = fitz.open(input_path)
    pages = _parse_pages(args.pages, doc.page_count)
    doc.close()

    replaced = replace_text_in_pdf(
        input_path=input_path,
        output_path=args.output,
        old=args.old,
        new=args.new,
        pages=pages,
        expand=args.expand,
        dry_run=args.dry_run,
    )

    if args.dry_run:
        print(f"Найдено: {replaced}")
    else:
        print(f"Заменено: {replaced}")
        print(f"Сохранено в {args.output}")


if __name__ == "__main__":
    main()


# Запуск: python replace_text_in_pdf.py --old "АЛЬТЕОН-0401-ПИР-002-KM" --new "АЛЬТЕОН-0503-ПИР-002-KM" --output "АЛЬТЕОН-0503-output.pdf"