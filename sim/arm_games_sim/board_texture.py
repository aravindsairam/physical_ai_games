"""The board's printed top: squares, border and labels, drawn as seen by the top camera.

In that view world +x is up and world +y is left, so rank 1 is at the top and
file a is on the right.
"""
from pathlib import Path

PIXELS_PER_METRE = 6000
LIGHT, DARK = (196, 172, 134), (112, 128, 96)
BORDER, INK = (46, 40, 36), (245, 240, 228)
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"


def draw_board(path: Path, square: float, border: float) -> None:
    from PIL import Image, ImageDraw, ImageFont

    cell, edge = round(square * PIXELS_PER_METRE), round(border * PIXELS_PER_METRE)
    size = 8 * cell + 2 * edge
    image = Image.new("RGB", (size, size), BORDER)
    draw = ImageDraw.Draw(image)
    font = ImageFont.truetype(FONT, round(edge * 0.82))
    for row in range(8):                        # row 0 is rank 1, at the top of the image
        for col in range(8):                    # col 0 is file h, at the left
            rank, file_index = row + 1, 7 - col
            dark = (file_index + rank - 1) % 2 == 0          # a1 is dark
            x, y = edge + col * cell, edge + row * cell
            draw.rectangle([x, y, x + cell - 1, y + cell - 1], fill=DARK if dark else LIGHT)
    for i in range(8):
        middle = edge + i * cell + cell / 2
        for far in (edge / 2, size - edge / 2):
            draw.text((middle, far), "hgfedcba"[i], fill=INK, font=font, anchor="mm")
            draw.text((far, middle), str(i + 1), fill=INK, font=font, anchor="mm")
    path.parent.mkdir(parents=True, exist_ok=True)
    image.save(path)
