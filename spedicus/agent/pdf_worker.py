"""Read pages of a PDF: python pdf_worker.py ADDON_FOLDER FILE FIRST COUNT OUT_FOLDER

Prints JSON. A page without real text, such as a scan, is saved as a picture.
"""
import json
import struct
import sys
import zlib
from pathlib import Path


def png(width, height, rows):
    def part(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    return (b"\x89PNG\r\n\x1a\n" + part(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
            + part(b"IDAT", zlib.compress(b"".join(b"\0" + r for r in rows), 6)) + part(b"IEND", b""))


def main(addon, file, first, count, out):
    sys.path.insert(0, addon)
    import pypdfium2
    book, items = pypdfium2.PdfDocument(file), []
    total = len(book)
    for number in range(int(first), min(total, int(first) + int(count) - 1) + 1):
        page = book[number - 1]
        text = page.get_textpage().get_text_range().replace("\r\n", "\n").strip()
        item = {"page": number, "text": text}
        if len("".join(text.split())) < 25:
            # 1500 pixels on the long side keeps small print readable.
            picture = page.render(scale=1500 / max(page.get_size()), rev_byteorder=True, force_bitmap_format=2)
            raw, wide = bytes(picture.buffer), picture.width * 3
            item["picture"] = str(Path(out) / f"{number}.png")
            Path(item["picture"]).write_bytes(png(picture.width, picture.height, [
                raw[y * picture.stride:y * picture.stride + wide] for y in range(picture.height)]))
        items.append(item)
    print(json.dumps({"total": total, "pages": items}))


if __name__ == "__main__":
    main(*sys.argv[1:])
