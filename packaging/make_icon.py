"""앱 아이콘을 그린다. 실행: uv run python packaging/make_icon.py"""
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QImage, QPainter, QPen, QPolygonF

image = QImage(1024, 1024, QImage.Format.Format_ARGB32)
image.fill(Qt.GlobalColor.transparent)
p = QPainter(image)
p.setRenderHint(QPainter.RenderHint.Antialiasing)
p.setPen(Qt.PenStyle.NoPen)
p.setBrush(QColor("#c4302b"))
p.drawRoundedRect(QRectF(100, 100, 824, 824), 185, 185)
p.setBrush(QColor("white"))
p.drawRect(QRectF(457, 270, 110, 220))
p.drawPolygon(QPolygonF([QPointF(330, 470), QPointF(694, 470), QPointF(512, 660)]))
p.setPen(QPen(QColor("white"), 70, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
p.drawLine(330, 755, 694, 755)
p.end()
here = Path(__file__).parent
for name, size in (("icon.icns", 1024), ("icon.ico", 256)):
    scaled = image.scaled(size, size, mode=Qt.TransformationMode.SmoothTransformation)
    if not scaled.save(str(here / name)):
        raise SystemExit(f"{name}을 저장하지 못했습니다.")
