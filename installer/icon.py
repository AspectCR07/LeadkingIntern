"""Draws the app icon (the same mark as web/icon.svg: the company's winged red box) as a Windows .ico"""
import sys
from PIL import Image, ImageDraw

S, RED, INK = 16, "#C12026", "#111111"
im = Image.new("RGBA", (64 * S, 64 * S))
d = ImageDraw.Draw(im)
at = lambda *v: [x * S for x in v]


def curve(p, w=2.4):
    """A cubic curve drawn as overlapping dots, which gives round ends"""
    (x0, y0), (x1, y1), (x2, y2), (x3, y3) = p
    for i in range(401):
        t = i / 400
        u = 1 - t
        x = u ** 3 * x0 + 3 * u * u * t * x1 + 3 * u * t * t * x2 + t ** 3 * x3
        y = u ** 3 * y0 + 3 * u * u * t * y1 + 3 * u * t * t * y2 + t ** 3 * y3
        d.ellipse(at(x - w / 2, y - w / 2, x + w / 2, y + w / 2), fill=INK)


d.rounded_rectangle(at(0, 0, 64, 64), 12 * S, fill="white", outline="#E0D9D9", width=2 * S)
for face in ((19, 25, 39, 25, 39, 48, 19, 48), (19, 25, 26, 17, 46, 17, 39, 25), (39, 25, 46, 17, 46, 40, 39, 48)):
    points = [(face[i] * S, face[i + 1] * S) for i in range(0, 8, 2)]
    d.polygon(points, fill=RED)
    d.line(points + points[:2], fill=INK, width=int(2.4 * S), joint="curve")
for wing in (((17, 29), (11, 29), (7, 25), (5, 18)), ((17, 34), (12, 34), (8, 31), (6, 25)), ((17, 39), (13, 39), (10, 37), (8, 32)),
             ((48, 27), (54, 27), (57, 24), (59, 18)), ((48, 32), (53, 32), (56, 30), (58, 25)), ((48, 37), (52, 37), (54, 35), (56, 32))):
    curve(wing)
im.resize((256, 256), Image.LANCZOS).save(sys.argv[1], sizes=[(n, n) for n in (16, 24, 32, 48, 64, 128, 256)])
