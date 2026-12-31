"""Regenerate the hicolor PNG icons from musicotekor.svg (needs PySide6 with QtSvg).

    python3 packaging/icons/render_icons.py
"""
import sys
from pathlib import Path

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QGuiApplication, QImage, QPainter
from PySide6.QtSvg import QSvgRenderer

HERE = Path(__file__).resolve().parent
SIZES = (16, 22, 24, 32, 48, 64, 128, 256, 512)

app = QGuiApplication(sys.argv[:1] + ["-platform", "offscreen"])
renderer = QSvgRenderer(str(HERE / "musicotekor.svg"))
for size in SIZES:
    image = QImage(size, size, QImage.Format.Format_ARGB32)
    image.fill(Qt.GlobalColor.transparent)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    renderer.render(painter, QRectF(0, 0, size, size))
    painter.end()
    target = HERE / "hicolor" / f"{size}x{size}" / "apps" / "musicotekor.png"
    target.parent.mkdir(parents=True, exist_ok=True)
    image.save(str(target), "PNG")
    print(target.relative_to(HERE))
scalable = HERE / "hicolor" / "scalable" / "apps" / "musicotekor.svg"
scalable.parent.mkdir(parents=True, exist_ok=True)
scalable.write_bytes((HERE / "musicotekor.svg").read_bytes())
print(scalable.relative_to(HERE))
