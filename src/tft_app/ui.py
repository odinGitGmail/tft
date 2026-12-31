"""S19 阵容主界面：欢迎页、预设反推和合奏推荐。"""

from __future__ import annotations

import math
import sys

from PySide6.QtCore import QEvent, QMimeData, QPoint, QPointF, QRect, QRectF, QSize, Qt, QThread, QTimer, Signal
from PySide6.QtGui import QColor, QDrag, QEnterEvent, QFont, QPainter, QPainterPath, QPen, QPixmap, QPolygonF
from PySide6.QtSvg import QSvgRenderer
from shiboken6 import isValid
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLayout,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from tft_app import APP_VERSION
from tft_app.catalog import SONA_KEY, Catalog, PresetLineup, Unit, load_catalog, resolve_preset_lineup
from tft_app.codes import decode_code, encode_codes
from tft_app.paths import resource_dir
from tft_app.preset import plan_preset
from tft_app.score import board_traits, default_stars, format_trait_count, nonunique_active_names, score_board
from tft_app.smeech_unlock import UnlockQuery, find_unlock_lineups, required_blocked_reason
from tft_app.solver import plan_group
from tft_app.state import (
    apply_preset_overlay,
    apply_strong_low_cost_stamp,
    delete_preset_record,
    drop_invalid_program_records,
    find_user_lineup,
    group_record,
    load_state,
    move_preset_order,
    new_user_lineup,
    new_user_preset,
    prepend_preset_order,
    save_group_boards,
    save_state,
    user_lineups_for,
)
from tft_app.updater import update_from_official

COST_COLORS = {
    1: "#8d8d8d",
    2: "#2f9e44",
    3: "#2f6fed",
    4: "#9b59d0",
    5: "#d4a017",
    7: "#d4a017",
}

STYLE = """
QMainWindow, QWidget { background: #140c22; color: #f4ead2; font-size: 14px; }
QLabel { background: transparent; }
QLineEdit { background: #221536; border: 1px solid #4a3568; border-radius: 8px; padding: 6px 8px; color: #f4ead2; }
QFrame#picker { background: #1d1330; border: 1px solid #3a2a55; border-radius: 10px; }
QFrame#pickCell { background: #221536; border: 2px solid #3a2a55; border-radius: 10px; }
QFrame#pickCell[selected="true"] { border: 2px solid #f3d48a; background: #3a2758; }
QFrame#chip { background: #2a1c40; border: 1px solid #6b3fa0; border-radius: 12px; }
QPushButton { background: #c9a24a; color: #1a1020; border: none; border-radius: 8px; padding: 7px 12px; font-weight: 600; }
QPushButton:hover { background: #e0bc67; }
QPushButton#ghost { background: #2a1c40; color: #f4ead2; }
QPushButton#cost { background: #2a1c40; color: #f4ead2; padding: 5px 10px; }
QPushButton#cost[active="true"] { background: #d9f2d0; color: #1a1020; }
QCheckBox { color: #f4ead2; spacing: 6px; }
QFrame#emblemCell { background: #221536; border: 2px solid #3a2a55; border-radius: 10px; }
QFrame#emblemCell[selected="true"] { border: 2px solid #f3d48a; background: #3a2758; }
QFrame#conditionBar { background: #1d1330; border: 1px solid #3a2a55; border-radius: 10px; }
QPushButton#copyIcon { background: #2a1c40; color: #f3d48a; border: 1px solid #6b3fa0; border-radius: 8px; padding: 0; font-size: 15px; font-weight: 700; }
QPushButton#copyIcon:hover { background: #3a2758; color: #e0bc67; }
QLabel#title { font-size: 26px; font-weight: 700; color: #f3d48a; }
QLabel#muted { color: #cbb9e6; }
QFrame#card { background: #1d1330; border: 1px solid #3d2b58; border-radius: 14px; }
QScrollArea { border: none; }
QMenuBar { background: #1d1330; color: #f4ead2; }
QMenuBar::item { background: transparent; padding: 6px 12px; }
QMenuBar::item:selected { background: #3a2758; }
QMenu { background: #1d1330; color: #f4ead2; border: 1px solid #3a2a55; }
QMenu::item:selected { background: #3a2758; }
QLabel#presetName { background: transparent; font-size: 16px; font-weight: 700; color: #f3d48a; }
QFrame#presetRow { background: #1d1330; border: none; border-radius: 10px; }
"""


class FlowLayout(QLayout):
    """已选标签自动换行。"""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._items = []
        self.setContentsMargins(0, 0, 0, 0)
        self.setSpacing(6)

    def addItem(self, item) -> None:
        self._items.append(item)

    def count(self) -> int:
        return len(self._items)

    def itemAt(self, index: int):
        if 0 <= index < len(self._items):
            return self._items[index]
        return None

    def takeAt(self, index: int):
        if 0 <= index < len(self._items):
            return self._items.pop(index)
        return None

    def expandingDirections(self):
        return Qt.Orientation(0)

    def hasHeightForWidth(self) -> bool:
        return True

    def heightForWidth(self, width: int) -> int:
        return self._do_layout(QRect(0, 0, width, 0), True)

    def setGeometry(self, rect: QRect) -> None:
        super().setGeometry(rect)
        self._do_layout(rect, False)

    def sizeHint(self) -> QSize:
        return self.minimumSize()

    def minimumSize(self) -> QSize:
        size = QSize()
        for item in self._items:
            size = size.expandedTo(item.minimumSize())
        margins = self.contentsMargins()
        size += QSize(margins.left() + margins.right(), margins.top() + margins.bottom())
        return size

    def _do_layout(self, rect: QRect, test_only: bool) -> int:
        x = rect.x()
        y = rect.y()
        line_height = 0
        for item in self._items:
            hint = item.sizeHint()
            next_x = x + hint.width() + self.spacing()
            if next_x - self.spacing() > rect.right() and line_height > 0:
                x = rect.x()
                y = y + line_height + self.spacing()
                next_x = x + hint.width() + self.spacing()
                line_height = 0
            if not test_only:
                item.setGeometry(QRect(QPoint(x, y), hint))
            x = next_x
            line_height = max(line_height, hint.height())
        return y + line_height - rect.y()


class UpdateWorker(QThread):
    finished_ok = Signal(str)
    failed = Signal(str)

    def run(self) -> None:
        try:
            message = update_from_official()
        except Exception as exc:  # 网络和解析错误都回到界面提示
            self.failed.emit(str(exc))
            return
        self.finished_ok.emit(message)


def _lock_pixmap(size: int) -> QPixmap:
    """画解锁弈子角标：深色圆底加浅色锁。"""
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(QColor("#d8d8d8"))
    painter.setBrush(QColor(18, 18, 18, 220))
    painter.drawEllipse(1, 1, size - 2, size - 2)
    body = max(6, size // 2)
    left = (size - body) // 2
    top = size // 2 - 1
    painter.setBrush(QColor("#f2f2f2"))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.drawRoundedRect(left, top, body, max(5, size // 3), 1, 1)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.setPen(QColor("#f2f2f2"))
    painter.drawArc(left + 1, top - body // 2, body - 2, body, 0, 180 * 16)
    painter.end()
    return pixmap


class UnitTip(QFrame):
    """弈子悬停提示：名称、职业、费用和羁绊。"""

    def __init__(self) -> None:
        super().__init__(None, Qt.WindowType.ToolTip)
        self.setObjectName("unitTip")
        self.setStyleSheet(
            "QFrame#unitTip { background: #111111; border: 1px solid #3a3a3a; }"
            "QLabel { color: #f2f2f2; background: transparent; }"
        )
        box = QVBoxLayout(self)
        box.setContentsMargins(10, 8, 10, 8)
        box.setSpacing(4)
        head = QHBoxLayout()
        self.name = QLabel()
        self.name.setStyleSheet("font-size: 14px; font-weight: 700; color: #ffffff;")
        self.role = QLabel()
        self.role.setStyleSheet("font-size: 12px; color: #d0d0d0;")
        self.price = QLabel()
        self.price.setStyleSheet("font-size: 13px; font-weight: 700; color: #ffffff;")
        head.addWidget(self.name)
        head.addStretch()
        head.addWidget(self.role)
        head.addSpacing(8)
        head.addWidget(self.price)
        box.addLayout(head)
        self.traits = QLabel()
        self.traits.setStyleSheet("font-size: 12px; color: #f2f2f2;")
        box.addWidget(self.traits)
        self.unlock = QLabel()
        self.unlock.setWordWrap(True)
        self.unlock.setStyleSheet("font-size: 12px; color: #c8c8c8;")
        box.addWidget(self.unlock)

    def show_unit(self, unit: Unit, pos: QPoint) -> None:
        self.name.setText(unit.name)
        self.role.setText(unit.role)
        self.price.setText(str(unit.price))
        self.traits.setText("\n".join(unit.traits))
        self.unlock.setText(unit.unlock_desc)
        self.unlock.setVisible(unit.needs_unlock())
        self.adjustSize()
        self.move(pos + QPoint(12, 16))
        self.show()


_UNIT_TIP: UnitTip | None = None


def _unit_tip() -> UnitTip:
    global _UNIT_TIP
    if _UNIT_TIP is None:
        _UNIT_TIP = UnitTip()
    return _UNIT_TIP


class StarPortrait(QLabel):
    clicked = Signal()

    def __init__(self) -> None:
        super().__init__()
        self._unit: Unit | None = None
        self.setMouseTracking(True)

    def bind_unit(self, unit: Unit) -> None:
        self._unit = unit
        if unit.needs_unlock():
            badge = QLabel(self)
            badge.setObjectName("lockBadge")
            size = max(16, self.width() // 3)
            badge.setFixedSize(size, size)
            badge.setPixmap(_lock_pixmap(size))
            badge.move(self.width() - size - 1, self.height() - size - 1)
            badge.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            badge.show()

    def enterEvent(self, event: QEnterEvent) -> None:
        if self._unit is not None:
            _unit_tip().show_unit(self._unit, self.mapToGlobal(self.rect().bottomRight()))
        super().enterEvent(event)

    def leaveEvent(self, event: QEvent) -> None:
        _unit_tip().hide()
        super().leaveEvent(event)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
        super().mousePressEvent(event)


class PresetRow(QFrame):
    reordered = Signal(str, str)

    def __init__(self, preset_id: str) -> None:
        super().__init__()
        self.preset_id = preset_id
        self.setObjectName("presetRow")
        self.setAcceptDrops(True)
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        self._press_pos = None

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._press_pos = event.position().toPoint()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        if self._press_pos is None or not (event.buttons() & Qt.MouseButton.LeftButton):
            return
        if (event.position().toPoint() - self._press_pos).manhattanLength() < QApplication.startDragDistance():
            return
        drag = QDrag(self)
        mime = QMimeData()
        mime.setText(self.preset_id)
        drag.setMimeData(mime)
        self.setCursor(Qt.CursorShape.ClosedHandCursor)
        drag.exec(Qt.DropAction.MoveAction)
        # 拖完后列表可能已经重建，旧行不能再改样式。
        if isValid(self):
            self.setCursor(Qt.CursorShape.OpenHandCursor)
            self._press_pos = None

    def dragEnterEvent(self, event) -> None:
        if event.mimeData().hasText() and event.mimeData().text() != self.preset_id:
            event.acceptProposedAction()

    def dropEvent(self, event) -> None:
        source_id = event.mimeData().text()
        if source_id and source_id != self.preset_id:
            self.reordered.emit(source_id, self.preset_id)
            event.acceptProposedAction()


class PickCell(QFrame):
    clicked = Signal(str)

    def __init__(self, unit: Unit) -> None:
        super().__init__()
        self.unit = unit
        self.unit_key = unit.key
        self.setObjectName("pickCell")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setProperty("selected", False)
        self.setMouseTracking(True)

    def enterEvent(self, event: QEnterEvent) -> None:
        _unit_tip().show_unit(self.unit, self.mapToGlobal(self.rect().bottomRight()))
        super().enterEvent(event)

    def leaveEvent(self, event: QEvent) -> None:
        _unit_tip().hide()
        super().leaveEvent(event)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit(self.unit_key)
        super().mousePressEvent(event)

    def set_selected(self, selected: bool) -> None:
        self.setProperty("selected", selected)
        self.style().unpolish(self)
        self.style().polish(self)


class EmblemChip(QFrame):
    """转职纹章：左键加 1，右键减 1。"""

    changed = Signal(str, int)

    def __init__(self, trait_name: str, item_name: str, pixmap: QPixmap) -> None:
        super().__init__()
        self.trait_name = trait_name
        self.count = 0
        self.setObjectName("emblemCell")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setProperty("selected", False)
        self.setFixedSize(52, 52)
        self.setToolTip(f"{item_name} · 左键加 1，右键减 1")
        self.icon = QLabel(self)
        self.icon.setGeometry(6, 6, 40, 40)
        self.icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.icon.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        if pixmap.isNull():
            self.icon.setText(trait_name[:1])
        else:
            self.icon.setPixmap(pixmap)
        self.badge = QLabel(self)
        self.badge.setGeometry(30, 2, 20, 16)
        self.badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.badge.setStyleSheet(
            "background:#c9a24a; color:#1a1020; border-radius:8px; font-size:11px; font-weight:700;"
        )
        self.badge.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.badge.hide()

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.changed.emit(self.trait_name, 1)
        elif event.button() == Qt.MouseButton.RightButton:
            self.changed.emit(self.trait_name, -1)
        super().mousePressEvent(event)

    def set_count(self, count: int) -> None:
        self.count = max(0, int(count))
        selected = self.count > 0
        self.setProperty("selected", selected)
        self.style().unpolish(self)
        self.style().polish(self)
        if selected:
            self.badge.setText(str(self.count))
            self.badge.show()
        else:
            self.badge.hide()


class LineupDialog(QDialog):
    def __init__(
        self,
        parent,
        title: str = "",
        code: str = "",
        window_title: str = "录入阵容",
        require_name: bool = False,
    ) -> None:
        super().__init__(parent)
        self.require_name = require_name
        self.setWindowTitle(window_title)
        layout = QFormLayout(self)
        self.title_edit = QLineEdit(title)
        self.code_edit = QLineEdit(code)
        layout.addRow("名称", self.title_edit)
        layout.addRow("阵容码", self.code_edit)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addRow(buttons)

    def values(self) -> tuple[str, str]:
        title = self.title_edit.text().strip()
        if not title and not self.require_name:
            title = "我的阵容"
        return title, self.code_edit.text().strip()


class BoardCard(QFrame):
    star_changed = Signal(str, int)
    expanded_changed = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("card")
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Minimum)
        self.layout_box = QVBoxLayout(self)
        self.title = QLabel()
        self.title.setStyleSheet("font-size: 18px; font-weight: 700; color: #f3d48a;")
        self.meta = QLabel()
        self.meta.setObjectName("muted")
        self.note = QLabel()
        self.note.setObjectName("muted")
        self.note.setWordWrap(True)
        self.traits_host = QWidget()
        self.traits_box = QVBoxLayout(self.traits_host)
        self.traits_box.setContentsMargins(0, 4, 0, 0)
        self.traits_box.setSpacing(4)
        self.units_host = QWidget()
        self.units_row = QHBoxLayout(self.units_host)
        self.units_row.setContentsMargins(0, 0, 0, 0)
        self.copy_button = QPushButton("⧉")
        self.copy_button.setObjectName("copyIcon")
        self.copy_button.setToolTip("复制阵容码")
        self.copy_button.setFixedSize(28, 28)
        self.copy_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.header = QHBoxLayout()
        self.header.addWidget(self.title)
        self.header.addStretch()
        self.header.addWidget(self.copy_button)
        self.layout_box.addLayout(self.header)
        self.layout_box.addWidget(self.meta)
        self.layout_box.addWidget(self.units_host)
        self.layout_box.addWidget(self.note)
        self.layout_box.addWidget(self.traits_host)
        self._code = ""
        self._collapsible = False
        self._expanded = True
        self._trait_fold = False
        self._traits_open = True
        self._meta_in_header = False
        self.copy_button.clicked.connect(self._copy)
        self.title.installEventFilter(self)
        self.installEventFilter(self)

    def _copy(self) -> None:
        QApplication.clipboard().setText(self._code)

    def enable_collapse(self) -> None:
        """合奏解锁卡组默认收起，只留标题行。"""
        self._collapsible = True
        self._expanded = False
        self.title.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._apply_expand_state()

    def enable_trait_fold(self) -> None:
        """合奏解锁卡组：综合分行加大，羁绊默认收起。"""
        self._trait_fold = True
        self._traits_open = False
        self._put_meta_in_header()
        self.meta.setObjectName("")
        self.meta.setStyleSheet("font-size: 20px; font-weight: 700; color: #f3d48a;")
        self.meta.setAlignment(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft)
        self.units_host.setCursor(Qt.CursorShape.PointingHandCursor)
        self.units_host.installEventFilter(self)
        self._apply_trait_fold()

    def eventFilter(self, watched, event) -> bool:
        if (
            self._collapsible
            and event.type() == QEvent.Type.MouseButtonPress
            and event.button() == Qt.MouseButton.LeftButton
            and watched in {self, self.title}
        ):
            self._expanded = not self._expanded
            self._apply_expand_state()
            self.expanded_changed.emit()
            return True
        if (
            self._trait_fold
            and event.type() == QEvent.Type.MouseButtonPress
            and event.button() == Qt.MouseButton.LeftButton
            and watched is not self.copy_button
            and (watched is self.units_host or self.units_host.isAncestorOf(watched))
        ):
            self._toggle_traits()
            return True
        return super().eventFilter(watched, event)

    def _put_meta_in_header(self) -> None:
        if self._meta_in_header:
            return
        self.layout_box.removeWidget(self.meta)
        self.header.insertWidget(1, self.meta, 0, Qt.AlignmentFlag.AlignVCenter)
        self._meta_in_header = True

    def _toggle_traits(self) -> None:
        self._traits_open = not self._traits_open
        self._apply_trait_fold()
        self.expanded_changed.emit()

    def _bind_trait_fold_clicks(self) -> None:
        """头像、名字、星级都属于弈子列表，点击后展开或收起羁绊。"""
        for index in range(self.units_row.count()):
            widget = self.units_row.itemAt(index).widget()
            if widget is None:
                continue
            widget.setCursor(Qt.CursorShape.PointingHandCursor)
            widget.installEventFilter(self)
            for child in widget.findChildren(QWidget):
                child.setCursor(Qt.CursorShape.PointingHandCursor)
                child.installEventFilter(self)

    def _apply_trait_fold(self) -> None:
        self.meta.setVisible(True)
        self.units_host.setVisible(True)
        self.note.setVisible(bool(self.note.text()))
        self.traits_host.setVisible(self._traits_open)
        self.setMinimumHeight(self.sizeHint().height())
        self.updateGeometry()

    def _apply_expand_state(self) -> None:
        if self._trait_fold:
            self._apply_trait_fold()
            return
        visible = (not self._collapsible) or self._expanded
        self.meta.setVisible(visible)
        self.units_host.setVisible(visible)
        self.note.setVisible(visible and bool(self.note.text()))
        self.traits_host.setVisible(visible)
        self.setMinimumHeight(self.sizeHint().height())
        self.updateGeometry()

    def show_board(self, catalog: Catalog, title: str, unit_keys: list[str], stars: dict, note: str, collab_keys: set[str], stored_code: str = "", portrait_size: int = 72, emblems: dict[str, int] | None = None) -> None:
        self.title.setText(title)
        self.title.setVisible(bool(title))
        units = []
        missing = []
        for key in unit_keys:
            unit = catalog.unit(key)
            if unit is None:
                missing.append(key)
            else:
                units.append(unit)
        while self.units_row.count():
            item = self.units_row.takeAt(0)
            widget = item.widget()
            if widget:
                widget.hide()
                widget.setParent(None)
                widget.deleteLater()
        for unit in units:
            star = int(stars.get(unit.key, 1) or 1)
            cell = QWidget()
            box = QVBoxLayout(cell)
            box.setContentsMargins(4, 4, 4, 4)
            portrait = StarPortrait()
            portrait.setFixedSize(portrait_size, portrait_size)
            portrait.setAlignment(Qt.AlignmentFlag.AlignCenter)
            portrait.setCursor(Qt.CursorShape.PointingHandCursor)
            path = resource_dir() / "units" / f"{unit.chess_id}.jpg"
            pixmap = QPixmap(str(path))
            if pixmap.isNull():
                portrait.setText(unit.name)
                portrait.setStyleSheet("background:#2a1c40; border-radius:8px;")
            else:
                portrait.setPixmap(pixmap.scaled(portrait_size, portrait_size, Qt.AspectRatioMode.KeepAspectRatioByExpanding, Qt.TransformationMode.SmoothTransformation))
            portrait.clicked.connect(lambda checked=False, key=unit.key, current=star: self.star_changed.emit(key, 1 if current >= 3 else current + 1))
            portrait.bind_unit(unit)
            name = QLabel(unit.name)
            name.setAlignment(Qt.AlignmentFlag.AlignCenter)
            stars_label = QLabel("★" * star + "☆" * (3 - star))
            stars_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            stars_label.setStyleSheet("color:#f3d48a;")
            box.addWidget(portrait, alignment=Qt.AlignmentFlag.AlignCenter)
            box.addWidget(name)
            box.addWidget(stars_label)
            self.units_row.addWidget(cell)
        self.units_row.addStretch()
        star_map = {unit.key: int(stars.get(unit.key, 1) or 1) for unit in units}
        scored = score_board(catalog, units, star_map, collab_keys, emblems)
        counts = board_traits(catalog, units, collab_keys, star_map, emblems)
        if self._trait_fold:
            self.meta.setText(
                f"综合分 {scored.total:.0f}      DPS {scored.dps:.0f}      存活 {scored.seconds:.1f} 秒      {len(units)} 人"
            )
        else:
            self.meta.setText(
                f"综合分 {scored.total:.0f}    DPS {scored.dps:.0f}    存活 {scored.seconds:.1f} 秒    {len(units)} 人"
            )
        extra = note
        if scored.guest_label and scored.guest_label not in extra:
            extra = (extra + " " if extra else "") + scored.guest_label
        if missing:
            extra = (extra + " " if extra else "") + "有弈子已不在当前数据里，这条记录仍保留。"
        self.note.setText(extra)
        self._fill_traits(catalog, counts)
        if self._trait_fold:
            self._bind_trait_fold_clicks()
        self._apply_expand_state()
        if stored_code:
            self._code = stored_code
        else:
            self._code = encode_codes([unit.tft_code for unit in units if unit.tft_code])

    def _clear_traits(self) -> None:
        while self.traits_box.count():
            item = self.traits_box.takeAt(0)
            widget = item.widget()
            if widget:
                widget.hide()
                widget.setParent(None)
                widget.deleteLater()

    def _svg_pixmap(self, path, size: int) -> QPixmap:
        """按屏幕倍率渲染完整 SVG，避免高分屏只画出一角。"""
        renderer = QSvgRenderer(str(path))
        if not renderer.isValid():
            return QPixmap()
        ratio = max(self.devicePixelRatioF(), 1.0)
        screen = QApplication.primaryScreen()
        if screen is not None:
            ratio = max(ratio, screen.devicePixelRatio())
        pixel = max(1, int(round(size * ratio)))
        pixmap = QPixmap(pixel, pixel)
        pixmap.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pixmap)
        renderer.render(painter)
        painter.end()
        pixmap.setDevicePixelRatio(ratio)
        return pixmap

    def _tint_pixmap(self, pixmap: QPixmap, color: str) -> QPixmap:
        """单色羁绊图标按激活状态着色，并保留原来的缩放倍率。"""
        tinted = QPixmap(pixmap.size())
        tinted.setDevicePixelRatio(pixmap.devicePixelRatio())
        tinted.fill(Qt.GlobalColor.transparent)
        painter = QPainter(tinted)
        painter.drawPixmap(0, 0, pixmap)
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceIn)
        painter.fillRect(tinted.rect(), QColor(color))
        painter.end()
        return tinted

    def _trait_icon(self, catalog: Catalog, name: str, active: bool, size: int = 22) -> QLabel:
        icon = QLabel()
        icon.setFixedSize(size, size)
        icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        info = catalog.traits.get(name)
        path = resource_dir() / "traits" / f"{info.key}.svg" if info and info.key else None
        pixmap = self._svg_pixmap(path, size) if path and path.exists() else QPixmap()
        color = "#f3d48a" if active else "#6f6288"
        if pixmap.isNull():
            icon.setText("◆")
            icon.setStyleSheet(f"color:{color};")
        else:
            icon.setPixmap(self._tint_pixmap(pixmap, color))
        return icon

    def _trait_row(self, catalog: Catalog, name: str, count: int, active: bool) -> QWidget:
        row = QWidget()
        line = QHBoxLayout(row)
        line.setContentsMargins(0, 0, 0, 0)
        line.setSpacing(8)
        line.addWidget(self._trait_icon(catalog, name, active), 0, Qt.AlignmentFlag.AlignVCenter)
        text = QLabel(format_trait_count(name, count))
        text.setStyleSheet("font-size: 16px; font-weight: 700; color: #f4ead2;" if active else "font-size: 16px; color: #8f7eaa;")
        text.setAlignment(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft)
        line.addWidget(text, 0, Qt.AlignmentFlag.AlignVCenter)
        line.addStretch()
        return row

    def _fill_traits(self, catalog: Catalog, counts: dict) -> None:
        """羁绊竖排显示：已激活在上，未激活在最下面。"""
        self._clear_traits()
        active_names = nonunique_active_names(catalog, counts)
        for name in active_names:
            self.traits_box.addWidget(self._trait_row(catalog, name, counts.get(name, 0), True))
        inactive = []
        for name, count in sorted(counts.items()):
            info = catalog.traits.get(name)
            if info is not None and info.unique:
                continue
            need = info.min_count if info else 1
            if 0 < count < need:
                inactive.append((name, count))
        if inactive:
            title = QLabel("未激活")
            title.setObjectName("muted")
            title.setStyleSheet("font-size: 14px; color: #8f7eaa; margin-top: 4px;")
            self.traits_box.addWidget(title)
            for name, count in inactive:
                self.traits_box.addWidget(self._trait_row(catalog, name, count, False))
        self.traits_host.adjustSize()
        self.updateGeometry()


class ArtifactBoard(QWidget):
    """神器页只读六边形棋盘，按截图站位画出弈子和装备。"""

    HEX_SIZE = 58
    ROWS = 4
    COLS = 7

    def __init__(self, catalog: Catalog, parent=None) -> None:
        super().__init__(parent)
        self.catalog = catalog
        self._slots = {(slot.row, slot.col): slot for slot in catalog.artifact_board}
        self.setMouseTracking(True)
        self.setMinimumSize(self.sizeHint())
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    def set_catalog(self, catalog: Catalog) -> None:
        self.catalog = catalog
        self._slots = {(slot.row, slot.col): slot for slot in catalog.artifact_board}
        self.update()

    def sizeHint(self) -> QSize:
        hex_w = math.sqrt(3) * self.HEX_SIZE
        width = int(self.COLS * hex_w + hex_w / 2 + 48)
        height = int((self.ROWS - 1) * 1.5 * self.HEX_SIZE + 2 * self.HEX_SIZE + 48)
        return QSize(width, height)

    def _radius(self) -> float:
        """按当前窗口放大六边形，装备图标才能看清。"""
        avail_w = max(240.0, self.width() - 48.0)
        avail_h = max(240.0, self.height() - 48.0)
        size_w = avail_w / (7.5 * math.sqrt(3))
        size_h = avail_h / 6.5
        return max(42.0, min(size_w, size_h, 96.0))

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        painter.fillRect(self.rect(), QColor("#100818"))
        origin_x, origin_y = self._origin()
        for row in range(self.ROWS):
            for col in range(self.COLS):
                cx, cy = self._center(row, col, origin_x, origin_y)
                slot = self._slots.get((row, col))
                if slot is None:
                    self._draw_empty_hex(painter, cx, cy)
                else:
                    self._draw_unit_hex(painter, cx, cy, slot)
        # 装备和锁定画在最上层，避免被下一排六边形盖住。
        for slot in self.catalog.artifact_board:
            cx, cy = self._center(slot.row, slot.col, origin_x, origin_y)
            unit = self.catalog.unit(slot.unit_key)
            if unit and unit.needs_unlock():
                self._draw_lock(painter, cx + self._radius() * 0.62, cy + 8)
            self._draw_items(painter, cx, cy + self._radius() * 0.42, slot.items)
        painter.end()

    def mouseMoveEvent(self, event) -> None:
        slot = self._slot_at(event.position().x(), event.position().y())
        if slot is None:
            self.setToolTip("")
            return
        unit = self.catalog.unit(slot.unit_key)
        names = []
        for equip_id in slot.items:
            item = self.catalog.items.get(equip_id)
            names.append(item.name if item else str(equip_id))
        unit_name = unit.name if unit else slot.unit_key
        item_text = "、".join(names) if names else "无装备"
        self.setToolTip(f"{unit_name}  {slot.stars}星\n{item_text}")

    def _board_size(self) -> tuple[float, float]:
        radius = self._radius()
        hex_w = math.sqrt(3) * radius
        width = self.COLS * hex_w + hex_w / 2
        height = (self.ROWS - 1) * 1.5 * radius + 2 * radius
        return width, height

    def _origin(self) -> tuple[float, float]:
        width, height = self._board_size()
        origin_x = max(24.0, (self.width() - width) / 2)
        origin_y = max(24.0, (self.height() - height) / 2)
        return origin_x, origin_y

    def _center(self, row: int, col: int, origin_x: float, origin_y: float) -> tuple[float, float]:
        radius = self._radius()
        hex_w = math.sqrt(3) * radius
        cx = origin_x + hex_w / 2 + col * hex_w + (hex_w / 2 if row % 2 else 0)
        cy = origin_y + radius + row * 1.5 * radius
        return cx, cy

    def _hex_polygon(self, cx: float, cy: float, size: float | None = None) -> QPolygonF:
        radius = self._radius() if size is None else size
        points = []
        for index in range(6):
            angle = math.radians(60 * index - 90)
            points.append(QPointF(cx + radius * math.cos(angle), cy + radius * math.sin(angle)))
        return QPolygonF(points)

    def _draw_empty_hex(self, painter: QPainter, cx: float, cy: float) -> None:
        radius = self._radius()
        painter.setPen(QPen(QColor("#2a2140"), 2))
        painter.setBrush(QColor("#161022"))
        painter.drawPolygon(self._hex_polygon(cx, cy, radius - 2))

    def _draw_unit_hex(self, painter: QPainter, cx: float, cy: float, slot) -> None:
        unit = self.catalog.unit(slot.unit_key)
        radius = self._radius()
        border = COST_COLORS.get(unit.price, "#8d8d8d") if unit else "#8d8d8d"
        path = QPainterPath()
        path.addPolygon(self._hex_polygon(cx, cy, radius - 3))
        painter.save()
        painter.setClipPath(path)
        portrait = self._portrait_pixmap(unit, int(radius * 2.1))
        if portrait.isNull():
            painter.fillPath(path, QColor("#2a1c40"))
            painter.setPen(QColor("#f4ead2"))
            painter.drawText(QRectF(cx - 40, cy - 12, 80, 24), Qt.AlignmentFlag.AlignCenter, unit.name if unit else slot.unit_key)
        else:
            painter.drawPixmap(int(cx - portrait.width() / 2), int(cy - portrait.height() / 2), portrait)
        painter.fillRect(QRectF(cx - radius, cy + radius * 0.12, radius * 2, radius), QColor(8, 6, 16, 150))
        painter.restore()
        painter.setPen(QPen(QColor(border), 3))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPolygon(self._hex_polygon(cx, cy, radius - 2))
        self._draw_stars(painter, cx, cy - radius + 16, slot.stars)
        if unit:
            self._draw_traits(painter, cx, cy - radius + 4, unit)
            self._draw_name(painter, cx, cy + radius * 0.08, unit.name)

    def _portrait_pixmap(self, unit: Unit | None, size: int) -> QPixmap:
        if unit is None:
            return QPixmap()
        path = resource_dir() / "units" / f"{unit.chess_id}.jpg"
        pixmap = QPixmap(str(path))
        if pixmap.isNull():
            return pixmap
        return pixmap.scaled(size, size, Qt.AspectRatioMode.KeepAspectRatioByExpanding, Qt.TransformationMode.SmoothTransformation)

    def _draw_stars(self, painter: QPainter, cx: float, cy: float, stars: int) -> None:
        painter.setPen(QColor("#f3d48a"))
        font = QFont(self.font())
        font.setPixelSize(11)
        painter.setFont(font)
        painter.drawText(QRectF(cx - 28, cy - 8, 56, 16), Qt.AlignmentFlag.AlignCenter, "★" * max(1, min(stars, 3)))

    def _draw_name(self, painter: QPainter, cx: float, cy: float, name: str) -> None:
        font = QFont(self.font())
        font.setPixelSize(13)
        font.setBold(True)
        painter.setFont(font)
        rect = QRectF(cx - 46, cy, 92, 20)
        painter.setPen(QColor("#120814"))
        for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            painter.drawText(rect.translated(dx, dy), Qt.AlignmentFlag.AlignCenter, name)
        painter.setPen(QColor("#ffffff"))
        painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, name)

    def _draw_traits(self, painter: QPainter, cx: float, cy: float, unit: Unit) -> None:
        traits = list(unit.traits)[:2]
        if not traits:
            return
        badge = 11
        start = cx - (len(traits) * (badge * 2 + 2) - 2) / 2
        for index, name in enumerate(traits):
            bx = start + index * (badge * 2 + 2) + badge
            painter.setPen(QPen(QColor("#6b5a88"), 1))
            painter.setBrush(QColor("#2a2140"))
            painter.drawPolygon(self._hex_polygon(bx, cy, badge))
            pixmap = self._trait_pixmap(name, 12)
            if not pixmap.isNull():
                painter.drawPixmap(int(bx - 6), int(cy - 6), pixmap)

    def _trait_pixmap(self, name: str, size: int) -> QPixmap:
        info = self.catalog.traits.get(name)
        path = resource_dir() / "traits" / f"{info.key}.svg" if info and info.key else None
        if path is None or not path.exists():
            return QPixmap()
        renderer = QSvgRenderer(str(path))
        if not renderer.isValid():
            return QPixmap()
        pixmap = QPixmap(size, size)
        pixmap.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pixmap)
        renderer.render(painter)
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceIn)
        painter.fillRect(pixmap.rect(), QColor("#f4ead2"))
        painter.end()
        return pixmap

    def _draw_items(self, painter: QPainter, cx: float, cy: float, equip_ids: tuple[int, ...]) -> None:
        if not equip_ids:
            return
        size = max(20, int(self._radius() * 0.38))
        gap = 2
        total = len(equip_ids) * size + (len(equip_ids) - 1) * gap
        left = cx - total / 2
        for index, equip_id in enumerate(equip_ids):
            x = left + index * (size + gap)
            path = resource_dir() / "items" / f"{equip_id}.png"
            pixmap = QPixmap(str(path))
            painter.setPen(QPen(QColor("#d9783a"), 1.5))
            painter.setBrush(QColor("#1a1020"))
            painter.drawRoundedRect(QRectF(x, cy, size, size), 3, 3)
            if not pixmap.isNull():
                painter.drawPixmap(int(x + 1), int(cy + 1), pixmap.scaled(size - 2, size - 2, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))

    def _draw_lock(self, painter: QPainter, cx: float, cy: float) -> None:
        painter.setPen(QPen(QColor("#d7e6ff"), 1.4))
        painter.setBrush(QColor("#1d4f9a"))
        painter.drawEllipse(QPointF(cx, cy), 8, 8)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawArc(QRectF(cx - 3.2, cy - 6.2, 6.4, 6.4), 0, 180 * 16)
        painter.setBrush(QColor("#d7e6ff"))
        painter.drawRoundedRect(QRectF(cx - 3.4, cy - 1.2, 6.8, 5.2), 1, 1)

    def _slot_at(self, x: float, y: float):
        origin_x, origin_y = self._origin()
        best = None
        best_dist = self._radius()
        for slot in self.catalog.artifact_board:
            cx, cy = self._center(slot.row, slot.col, origin_x, origin_y)
            dist = math.hypot(x - cx, y - cy)
            if dist < best_dist:
                best = slot
                best_dist = dist
        return best


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle(f"云顶 S19 阵容 {APP_VERSION}")
        self.resize(1680, 900)
        self.catalog = load_catalog()
        self.state = load_state()
        apply_strong_low_cost_stamp(self.catalog, self.state)
        apply_preset_overlay(self.catalog, self.state)
        save_state(self.state)
        removed = drop_invalid_program_records(self.catalog, self.state)
        if removed:
            save_state(self.state)
        self.current_group_id = 0
        self.selected_keys: list[str] = []
        self.pick_cells: dict[str, PickCell] = {}
        self.emblem_counts: dict[str, int] = {}
        self.emblem_chips: dict[str, EmblemChip] = {}
        self.exclude_cost_boxes: dict[int, QCheckBox] = {}
        self.cost_filter = 0
        self.collab_only = False
        self.cost_buttons: dict[int, QPushButton] = {}
        self.worker: UpdateWorker | None = None
        self.preset_cache: dict[str, list] = {}
        self.current_preset_id = ""
        self.preset_stars: dict[str, dict[str, int]] = {}

        self._build_menu()
        shell = QWidget()
        self.setCentralWidget(shell)
        shell_layout = QVBoxLayout(shell)
        self.stack = QStackedWidget()
        self.stack.addWidget(self._build_welcome_page())
        collab_page = QWidget()
        outer = QVBoxLayout(collab_page)
        left_title = QLabel("本局弈子")
        left_title.setStyleSheet("font-size: 18px; font-weight: 700;")
        hint = QLabel("点选弈子后，右侧列出可解锁史密奇的卡组。最多 9 人。纹章左键加 1，右键减 1。")
        hint.setObjectName("muted")
        hint.setWordWrap(True)
        self.pick_count = QLabel("0 已选")
        self.pick_count.setObjectName("muted")
        title_row = QHBoxLayout()
        title_row.addWidget(left_title)
        title_row.addStretch()
        title_row.addWidget(self.pick_count)

        self.chip_host = QWidget()
        self.chip_layout = FlowLayout(self.chip_host)
        chip_row = QHBoxLayout()
        chip_row.addWidget(self.chip_host, 1)
        self.collab_button = QPushButton("合奏")
        self.collab_button.setObjectName("cost")
        self.collab_button.setProperty("active", False)
        self.collab_button.clicked.connect(self._toggle_collab_filter)
        chip_row.addWidget(self.collab_button, alignment=Qt.AlignmentFlag.AlignTop)
        self.clear_button = QPushButton("清除")
        self.clear_button.setObjectName("ghost")
        self.clear_button.clicked.connect(self._clear_selection)
        chip_row.addWidget(self.clear_button, alignment=Qt.AlignmentFlag.AlignTop)

        condition = QFrame()
        condition.setObjectName("conditionBar")
        condition_layout = QVBoxLayout(condition)
        condition_layout.setContentsMargins(10, 8, 10, 8)
        emblem_title = QLabel("转职纹章")
        emblem_title.setStyleSheet("font-size: 16px; font-weight: 700;")
        self.emblem_host = QWidget()
        self.emblem_host.setMinimumHeight(56)
        self.emblem_layout = FlowLayout(self.emblem_host)
        restrict_row = QHBoxLayout()
        for price, label in ((4, "排除 4 费"), (5, "排除 5 费"), (7, "排除 7 费")):
            box = QCheckBox(label)
            box.setChecked(True)
            self.exclude_cost_boxes[price] = box
            restrict_row.addWidget(box)
        self.exclude_unlock_box = QCheckBox("排除需解锁弈子")
        self.exclude_unlock_box.setChecked(False)
        for box in (*self.exclude_cost_boxes.values(), self.exclude_unlock_box):
            box.toggled.connect(self._on_unlock_filter_changed)
        restrict_row.addWidget(self.exclude_unlock_box)
        restrict_row.addStretch()
        condition_layout.addWidget(emblem_title)
        condition_layout.addWidget(self.emblem_host)
        condition_layout.addLayout(restrict_row)

        body = QHBoxLayout()
        left = QVBoxLayout()
        search_row = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText("棋子名 / 简称 / 拼音，如 bd、死歌")
        self.search.textChanged.connect(self._refresh_picker_visibility)
        search_row.addWidget(self.search, 1)

        cost_row = QHBoxLayout()
        for price, label in ((0, "全部"), (1, "1 费"), (2, "2 费"), (3, "3 费"), (4, "4 费"), (5, "5 费"), (7, "7 费")):
            button = QPushButton(label)
            button.setObjectName("cost")
            button.setProperty("active", price == 0)
            button.clicked.connect(lambda _checked=False, value=price: self._set_cost_filter(value))
            self.cost_buttons[price] = button
            cost_row.addWidget(button)
        cost_row.addStretch()

        picker_host = QFrame()
        picker_host.setObjectName("picker")
        picker_layout = QVBoxLayout(picker_host)
        self.pick_grid = QGridLayout()
        self.pick_grid.setSpacing(8)
        picker_layout.addLayout(self.pick_grid)
        picker_layout.addStretch()
        picker_scroll = QScrollArea()
        picker_scroll.setWidgetResizable(True)
        picker_scroll.setWidget(picker_host)
        picker_scroll.setMinimumHeight(280)

        left.addLayout(search_row)
        left.addLayout(cost_row)
        left.addWidget(picker_scroll, 1)
        body.addLayout(left, 2)

        right_host = QWidget()
        self.collab_right_host = right_host
        self.right = QVBoxLayout(right_host)
        self.right.addStretch()
        self.collab_right_scroll = QScrollArea()
        self.collab_right_scroll.setWidgetResizable(True)
        self.collab_right_scroll.setWidget(right_host)
        body.addWidget(self.collab_right_scroll, 3)
        outer.addLayout(title_row)
        outer.addWidget(hint)
        outer.addLayout(chip_row)
        outer.addWidget(condition)
        outer.addLayout(body, 1)
        self.stack.addWidget(collab_page)
        self.stack.addWidget(self._build_preset_list_page())
        self.stack.addWidget(self._build_preset_detail_page())
        self.stack.addWidget(self._build_artifact_page())
        shell_layout.addWidget(self.stack, 1)
        self._show_welcome()
        self._fill_picker()
        self._fill_emblems()
        self._refresh_selection_view()
        self._render_unlocks()
        if self.catalog.warnings and self.stack.currentIndex() != 0:
            self.statusBar().showMessage("；".join(self.catalog.warnings[:3]))
        elif self.stack.currentIndex() == 0:
            self.statusBar().clearMessage()

    def _build_menu(self) -> None:
        menu = self.menuBar()
        lineup_menu = menu.addMenu("阵容")
        preset_action = lineup_menu.addAction("预设阵容")
        preset_action.triggered.connect(self._show_preset_list)
        collab_action = lineup_menu.addAction("合奏")
        collab_action.triggered.connect(self._show_collab)
        artifact_action = lineup_menu.addAction("神器")
        artifact_action.triggered.connect(self._show_artifact)
        help_menu = menu.addMenu("帮助")
        self.update_action = help_menu.addAction("更新")
        self.update_action.triggered.connect(self._start_update)

    def _build_welcome_page(self) -> QWidget:
        page = QWidget()
        box = QVBoxLayout(page)
        box.addStretch()
        title = QLabel("欢迎使用云顶 S19 阵容")
        title.setObjectName("title")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        box.addWidget(title)
        box.addStretch()
        return page

    def _build_artifact_page(self) -> QWidget:
        page = QWidget()
        box = QVBoxLayout(page)
        hint = QLabel("只读棋盘，站位和装备按截图固定。")
        hint.setObjectName("muted")
        box.addWidget(hint)
        self.artifact_board = ArtifactBoard(self.catalog)
        box.addWidget(self.artifact_board, 1)
        return page

    def _portrait_label(self, unit, size: int = 56) -> QLabel:
        portrait = QLabel()
        portrait.setFixedSize(size, size)
        portrait.setAlignment(Qt.AlignmentFlag.AlignCenter)
        path = resource_dir() / "units" / f"{unit.chess_id}.jpg"
        pixmap = QPixmap(str(path))
        if pixmap.isNull():
            portrait.setText(unit.name)
            portrait.setStyleSheet("background:#2a1c40; border-radius:8px;")
        else:
            portrait.setPixmap(pixmap.scaled(size, size, Qt.AspectRatioMode.KeepAspectRatioByExpanding, Qt.TransformationMode.SmoothTransformation))
        portrait.setToolTip(unit.name)
        return portrait

    def _build_preset_list_page(self) -> QWidget:
        page = QWidget()
        box = QVBoxLayout(page)
        top = QHBoxLayout()
        hint = QLabel("点详情查看终局和过渡。拖拽这一行可以调整顺序。")
        hint.setObjectName("muted")
        add_button = QPushButton("新增")
        add_button.clicked.connect(self._add_preset)
        top.addWidget(hint)
        top.addStretch()
        top.addWidget(add_button)
        box.addLayout(top)
        host = QWidget()
        self.preset_list_layout = QVBoxLayout(host)
        self.preset_list_layout.setContentsMargins(0, 0, 0, 0)
        self.preset_list_layout.setSpacing(8)
        self._fill_preset_list()
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(host)
        box.addWidget(scroll, 1)
        return page

    def _fill_preset_list(self) -> None:
        while self.preset_list_layout.count():
            item = self.preset_list_layout.takeAt(0)
            widget = item.widget()
            if widget:
                widget.deleteLater()
        for preset in self.catalog.presets:
            row = PresetRow(preset.id)
            row.reordered.connect(self._reorder_preset)
            line = QHBoxLayout(row)
            line.setContentsMargins(28, 10, 16, 10)
            name = QLabel(preset.name)
            name.setObjectName("presetName")
            name.setFixedWidth(140)
            name.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
            name.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
            line.addWidget(name)
            line.addSpacing(56)
            portraits = QHBoxLayout()
            portraits.setContentsMargins(0, 0, 0, 0)
            portraits.setSpacing(6)
            for key in preset.keys:
                unit = self.catalog.units.get(key)
                if unit is None:
                    continue
                portrait = self._portrait_label(unit, 52)
                portrait.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
                portraits.addWidget(portrait)
            portraits.addStretch()
            line.addLayout(portraits, 1)
            actions = QVBoxLayout()
            actions.setContentsMargins(0, 0, 0, 0)
            actions.setSpacing(6)
            detail = QPushButton("详情")
            detail.clicked.connect(lambda _checked=False, preset_id=preset.id: self._show_preset_detail(preset_id))
            delete = QPushButton("删除")
            delete.setObjectName("ghost")
            delete.clicked.connect(lambda _checked=False, preset_id=preset.id: self._delete_preset(preset_id))
            actions.addWidget(detail)
            actions.addWidget(delete)
            line.addLayout(actions)
            self.preset_list_layout.addWidget(row)
        self.preset_list_layout.addStretch()

    def _build_preset_detail_page(self) -> QWidget:
        page = QWidget()
        box = QVBoxLayout(page)
        top = QHBoxLayout()
        back = QPushButton("返回列表")
        back.setObjectName("ghost")
        back.clicked.connect(self._show_preset_list)
        self.preset_detail_title = QLabel()
        self.preset_detail_title.setStyleSheet("font-size: 18px; font-weight: 700;")
        left_head = QHBoxLayout()
        left_head.setContentsMargins(0, 0, 0, 0)
        left_head.addWidget(self.preset_detail_title)
        left_head.addStretch()
        left_head.addWidget(back)
        right_head = QWidget()
        top.addLayout(left_head, 1)
        top.addWidget(right_head, 1)
        box.addLayout(top)
        body = QHBoxLayout()
        left_host = QWidget()
        self.preset_left_host = left_host
        self.preset_left = QVBoxLayout(left_host)
        right_host = QWidget()
        self.preset_right_host = right_host
        self.preset_right = QVBoxLayout(right_host)
        left_scroll = QScrollArea()
        left_scroll.setWidgetResizable(True)
        left_scroll.setWidget(left_host)
        right_scroll = QScrollArea()
        right_scroll.setWidgetResizable(True)
        right_scroll.setWidget(right_host)
        body.addWidget(left_scroll, 1)
        body.addWidget(right_scroll, 1)
        box.addLayout(body, 1)
        return page

    def _reset_collab_scroll(self) -> None:
        """点选或清除后，右侧列表回到最上边。"""
        self.collab_right_scroll.verticalScrollBar().setValue(0)

    def _refit_collab_right(self) -> None:
        self._fit_scroll_host(self.collab_right_host, self.right)

    def _fit_scroll_host(self, host: QWidget, layout) -> None:
        """卡片变高后，让滚动区域按内容高度撑开，避免互相重叠。"""
        height = layout.contentsMargins().top() + layout.contentsMargins().bottom()
        for index in range(layout.count()):
            item = layout.itemAt(index)
            widget = item.widget()
            if widget is not None:
                height += max(widget.minimumHeight(), widget.sizeHint().height(), widget.height())
            else:
                height += item.sizeHint().height()
            if index:
                height += layout.spacing()
        host.setMinimumHeight(max(height, 1))
        host.updateGeometry()

    def _clear_layout(self, layout) -> None:
        while layout.count():
            item = layout.takeAt(0)
            widget = item.widget()
            if widget:
                widget.hide()
                widget.setParent(None)
                widget.deleteLater()

    def _preset_by_id(self, preset_id: str) -> PresetLineup | None:
        for preset in self.catalog.presets:
            if preset.id == preset_id:
                return preset
        return None

    def _ensure_preset_boards(self, preset: PresetLineup) -> list:
        cached = self.preset_cache.get(preset.id)
        if cached:
            return cached
        planned = plan_preset(self.catalog, preset.keys)
        boards = []
        for board in planned:
            units = [self.catalog.units[key] for key in board.unit_keys if key in self.catalog.units]
            boards.append(
                {
                    "kind": board.kind,
                    "title": board.title,
                    "unit_keys": board.unit_keys,
                    "note": board.note,
                    "stars": default_stars(units, False),
                }
            )
        self.preset_cache[preset.id] = boards
        return boards

    def _show_welcome(self) -> None:
        self.stack.setCurrentIndex(0)
        self.statusBar().clearMessage()

    def _show_collab(self) -> None:
        self.stack.setCurrentIndex(1)
        self._render_unlocks()
        self.statusBar().showMessage("点选弈子后，右侧列出可解锁史密奇的卡组。")

    def _show_preset_list(self) -> None:
        self.stack.setCurrentIndex(2)
        self.statusBar().showMessage("点详情查看终局和反推过渡。")

    def _show_artifact(self) -> None:
        self.artifact_board.set_catalog(self.catalog)
        self.stack.setCurrentIndex(4)
        self.statusBar().showMessage("神器棋盘只可查看，不能拖动。")

    def _show_preset_detail(self, preset_id: str) -> None:
        preset = self._preset_by_id(preset_id)
        if preset is None:
            return
        self.current_preset_id = preset.id
        self.preset_detail_title.setText(preset.name)
        self.stack.setCurrentIndex(3)
        self._render_preset_detail()
        self.statusBar().showMessage(f"已打开预设「{preset.name}」。")

    def _render_preset_detail(self) -> None:
        preset = self._preset_by_id(self.current_preset_id)
        if preset is None:
            return
        self._clear_layout(self.preset_left)
        self._clear_layout(self.preset_right)
        boards = self._ensure_preset_boards(preset)
        for board in boards:
            card = BoardCard()
            stars = dict(board.get("stars") or {})
            stored = self.preset_stars.get(f"{preset.id}:{board['kind']}")
            if stored:
                stars.update(stored)
            card.show_board(
                self.catalog,
                board.get("title") or board.get("kind"),
                board.get("unit_keys") or [],
                stars,
                board.get("note") or "",
                set(),
                preset.code if board.get("kind") == "final" else "",
                56,
            )
            card.star_changed.connect(
                lambda key, star, kind=board["kind"]: self._change_preset_star(kind, key, star)
            )
            if board.get("kind") == "final":
                self.preset_left.addWidget(card)
            else:
                self.preset_right.addWidget(card)
        self.preset_left.addStretch()
        self.preset_right.addStretch()
        self._fit_scroll_host(self.preset_left_host, self.preset_left)
        self._fit_scroll_host(self.preset_right_host, self.preset_right)

    def _add_preset(self) -> None:
        dialog = LineupDialog(self, window_title="新增阵容", require_name=True)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        name, code = dialog.values()
        if not name:
            QMessageBox.warning(self, "名称无效", "请填写名称")
            return
        preset, warning = resolve_preset_lineup(self.catalog.by_code, "pending", name, code)
        if preset is None:
            QMessageBox.warning(self, "阵容码无效", warning)
            return
        record = new_user_preset(name, code)
        self.state.setdefault("user_presets", []).insert(0, record)
        prepend_preset_order(self.state, self.catalog, record["id"])
        save_state(self.state)
        apply_preset_overlay(self.catalog, self.state)
        self._fill_preset_list()
        self.statusBar().showMessage(f"已新增阵容「{name}」。")

    def _delete_preset(self, preset_id: str) -> None:
        preset = self._preset_by_id(preset_id)
        if preset is None:
            return
        answer = QMessageBox.question(self, "删除阵容", "删除这套阵容？")
        if answer != QMessageBox.StandardButton.Yes:
            return
        delete_preset_record(self.state, self.catalog, preset_id)
        save_state(self.state)
        apply_preset_overlay(self.catalog, self.state)
        self.preset_cache.pop(preset_id, None)
        if self.current_preset_id == preset_id:
            self.current_preset_id = ""
        self._fill_preset_list()
        self.statusBar().showMessage(f"已删除阵容「{preset.name}」。")

    def _reorder_preset(self, source_id: str, target_id: str) -> None:
        move_preset_order(self.state, self.catalog, source_id, target_id)
        save_state(self.state)
        apply_preset_overlay(self.catalog, self.state)
        # 等拖拽事件结束再重建列表，避免拖着的那一行被提前删掉。
        QTimer.singleShot(0, self._fill_preset_list)
        self.statusBar().showMessage("已调整阵容顺序。")

    def _change_preset_star(self, kind: str, unit_key: str, star: int) -> None:
        preset = self._preset_by_id(self.current_preset_id)
        if preset is None:
            return
        stamp = f"{preset.id}:{kind}"
        stars = dict(self.preset_stars.get(stamp) or {})
        stars[unit_key] = star
        self.preset_stars[stamp] = stars
        self._render_preset_detail()

    def _fill_picker(self) -> None:
        while self.pick_grid.count():
            item = self.pick_grid.takeAt(0)
            widget = item.widget()
            if widget:
                widget.deleteLater()
        self.pick_cells = {}
        columns = 4
        for index, unit in enumerate(self.catalog.picker_units()):
            cell = PickCell(unit)
            box = QVBoxLayout(cell)
            box.setContentsMargins(6, 6, 6, 6)
            portrait_host = QWidget()
            portrait_host.setFixedSize(68, 68)
            portrait = QLabel(portrait_host)
            portrait.setGeometry(0, 0, 68, 68)
            portrait.setAlignment(Qt.AlignmentFlag.AlignCenter)
            portrait.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
            path = resource_dir() / "units" / f"{unit.chess_id}.jpg"
            pixmap = QPixmap(str(path))
            if pixmap.isNull():
                portrait.setText(unit.name)
            else:
                portrait.setPixmap(
                    pixmap.scaled(68, 68, Qt.AspectRatioMode.KeepAspectRatioByExpanding, Qt.TransformationMode.SmoothTransformation)
                )
            if unit.needs_unlock():
                lock = QLabel(portrait_host)
                lock.setObjectName("lockBadge")
                lock.setFixedSize(18, 18)
                lock.setPixmap(_lock_pixmap(18))
                lock.move(48, 48)
                lock.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
            badge = QLabel(str(unit.price), portrait_host)
            badge.setGeometry(2, 2, 18, 18)
            badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
            badge.setStyleSheet(
                f"background:{COST_COLORS.get(unit.price, '#8d8d8d')}; color:white; border-radius:9px; font-size:11px; font-weight:700;"
            )
            badge.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
            name = QLabel(unit.name)
            name.setAlignment(Qt.AlignmentFlag.AlignCenter)
            name.setWordWrap(True)
            name.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
            box.addWidget(portrait_host, alignment=Qt.AlignmentFlag.AlignCenter)
            box.addWidget(name)
            cell.clicked.connect(self._toggle_pick)
            cell.set_selected(unit.key in self.selected_keys)
            self.pick_cells[unit.key] = cell
            self.pick_grid.addWidget(cell, index // columns, index % columns)
        self._refresh_picker_visibility()
        self._refresh_pick_count()

    def _refresh_picker_visibility(self) -> None:
        keyword = self.search.text()
        visible_index = 0
        columns = 4
        for unit in self.catalog.picker_units():
            cell = self.pick_cells.get(unit.key)
            if cell is None:
                continue
            visible = unit.matches(keyword) and (self.cost_filter == 0 or unit.price == self.cost_filter)
            if self.collab_only and unit.key not in self.catalog.all_collab_keys():
                visible = False
            cell.setVisible(visible)
            if visible:
                self.pick_grid.addWidget(cell, visible_index // columns, visible_index % columns)
                visible_index += 1

    def _toggle_collab_filter(self) -> None:
        """合奏按钮：显示合奏弈子，再点一次回到全部弈子。"""
        self.collab_only = not self.collab_only
        self.collab_button.setProperty("active", self.collab_only)
        self.collab_button.style().unpolish(self.collab_button)
        self.collab_button.style().polish(self.collab_button)
        self._refresh_picker_visibility()

    def _set_cost_filter(self, price: int) -> None:
        self.cost_filter = price
        for value, button in self.cost_buttons.items():
            button.setProperty("active", value == price)
            button.style().unpolish(button)
            button.style().polish(button)
        self._refresh_picker_visibility()

    def _refresh_pick_count(self) -> None:
        self.pick_count.setText(f"{len(self.selected_keys)} 已选")

    def _refresh_chips(self) -> None:
        while self.chip_layout.count():
            item = self.chip_layout.takeAt(0)
            widget = item.widget()
            if widget:
                widget.deleteLater()
        for key in self.selected_keys:
            unit = self.catalog.unit(key)
            if unit is None:
                continue
            chip = QFrame()
            chip.setObjectName("chip")
            row = QHBoxLayout(chip)
            row.setContentsMargins(6, 2, 4, 2)
            label = QLabel(unit.name)
            close_button = QPushButton("×")
            close_button.setObjectName("ghost")
            close_button.setFixedSize(22, 22)
            close_button.clicked.connect(lambda _checked=False, unit_key=key: self._toggle_pick(unit_key))
            row.addWidget(label)
            row.addWidget(close_button)
            self.chip_layout.addWidget(chip)
        for name, count in self.emblem_counts.items():
            if count <= 0:
                continue
            chip = QFrame()
            chip.setObjectName("chip")
            row = QHBoxLayout(chip)
            row.setContentsMargins(6, 2, 4, 2)
            label = QLabel(f"{name}×{count}")
            close_button = QPushButton("×")
            close_button.setObjectName("ghost")
            close_button.setFixedSize(22, 22)
            close_button.clicked.connect(lambda _checked=False, trait_name=name: self._clear_emblem(trait_name))
            row.addWidget(label)
            row.addWidget(close_button)
            self.chip_layout.addWidget(chip)
        has_choice = bool(self.selected_keys) or any(count > 0 for count in self.emblem_counts.values())
        self.chip_host.setMinimumHeight(36 if has_choice else 8)

    def _refresh_complete_list(self) -> None:
        while self.complete_layout.count():
            item = self.complete_layout.takeAt(0)
            widget = item.widget()
            if widget:
                widget.deleteLater()
        matched = self.catalog.match_groups(self.selected_keys) if self.selected_keys else []
        self.complete_title.setText(f"补全合奏名单    匹配 {len(matched)} 组" if self.selected_keys else "补全合奏名单")
        for group in matched:
            remain = [name for key, name in zip(group.keys, group.names) if key not in self.selected_keys]
            row = QHBoxLayout()
            text = QLabel("、".join(remain) if remain else "已选齐这套合奏")
            text.setWordWrap(True)
            button = QPushButton("补全")
            button.setObjectName("ghost")
            button.clicked.connect(lambda _checked=False, group_id=group.id: self._complete_group(group_id))
            host = QWidget()
            row.addWidget(text, 1)
            row.addWidget(button)
            host.setLayout(row)
            self.complete_layout.addWidget(host)

    def _refresh_selection_view(self) -> None:
        self._refresh_pick_count()
        self._refresh_chips()
        for key, cell in self.pick_cells.items():
            cell.set_selected(key in self.selected_keys)

    def _toggle_pick(self, unit_key: str) -> None:
        if unit_key in self.selected_keys:
            self.selected_keys.remove(unit_key)
        else:
            self.selected_keys.append(unit_key)
        self._refresh_selection_view()
        self._render_unlocks()

    def _complete_group(self, group_id: int) -> None:
        group = self.catalog.group(group_id)
        if group is None:
            return
        for key in group.keys:
            if key not in self.selected_keys:
                self.selected_keys.append(key)
        self.current_group_id = group_id
        self._refresh_selection_view()
        self._render_group()
        self.statusBar().showMessage(f"已补全第 {group_id} 套合奏，并直接给出推荐。")

    def _unlock_query(self) -> UnlockQuery:
        exclude_costs = frozenset(price for price, box in self.exclude_cost_boxes.items() if box.isChecked())
        emblems = {name: count for name, count in self.emblem_counts.items() if count > 0}
        return UnlockQuery(
            exclude_costs=exclude_costs,
            exclude_unlock=self.exclude_unlock_box.isChecked(),
            emblems=emblems,
        )

    def _fill_emblems(self) -> None:
        """合奏页顶部列出全部转职纹章。"""
        while self.emblem_layout.count():
            item = self.emblem_layout.takeAt(0)
            widget = item.widget()
            if widget:
                widget.deleteLater()
        self.emblem_chips = {}
        for emblem in self.catalog.emblem_items():
            path = resource_dir() / "items" / f"{emblem.equip_id}.png"
            pixmap = QPixmap(str(path))
            if pixmap.isNull():
                info = self.catalog.traits.get(emblem.trait)
                svg = resource_dir() / "traits" / f"{info.key}.svg" if info and info.key else None
                pixmap = QPixmap()
                if svg and svg.exists():
                    renderer = QSvgRenderer(str(svg))
                    pixmap = QPixmap(40, 40)
                    pixmap.fill(Qt.GlobalColor.transparent)
                    painter = QPainter(pixmap)
                    renderer.render(painter)
                    painter.end()
            else:
                pixmap = pixmap.scaled(40, 40, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
            chip = EmblemChip(emblem.trait, emblem.name, pixmap)
            chip.changed.connect(self._change_emblem)
            chip.set_count(self.emblem_counts.get(emblem.trait, 0))
            self.emblem_layout.addWidget(chip)
            self.emblem_chips[emblem.trait] = chip

    def _change_emblem(self, trait_name: str, delta: int) -> None:
        count = max(0, self.emblem_counts.get(trait_name, 0) + int(delta))
        if count:
            self.emblem_counts[trait_name] = count
        else:
            self.emblem_counts.pop(trait_name, None)
        chip = self.emblem_chips.get(trait_name)
        if chip is not None:
            chip.set_count(count)
        self._refresh_selection_view()
        self._render_unlocks()

    def _clear_emblem(self, trait_name: str) -> None:
        self.emblem_counts.pop(trait_name, None)
        chip = self.emblem_chips.get(trait_name)
        if chip is not None:
            chip.set_count(0)
        self._refresh_selection_view()
        self._render_unlocks()

    def _on_unlock_filter_changed(self, _checked: bool = False) -> None:
        self._render_unlocks()

    def _clear_selection(self) -> None:
        self.selected_keys = []
        self.emblem_counts = {}
        self.current_group_id = 0
        for chip in self.emblem_chips.values():
            chip.set_count(0)
        self._refresh_selection_view()
        self._render_unlocks()

    def _import_lineup_code(self) -> None:
        text = self.code_import.text().strip()
        try:
            tft_codes = decode_code(text)
        except ValueError as exc:
            QMessageBox.warning(self, "阵容码无效", str(exc))
            return
        selected, ignored = self.catalog.picker_keys_from_codes(tft_codes)
        self.selected_keys = selected
        self.current_group_id = 0
        self._refresh_selection_view()
        if ignored:
            QMessageBox.information(self, "已忽略部分弈子", "这些不在合奏头像墙上，未导入：\n" + "、".join(ignored))
        matched = self.catalog.match_groups(selected) if len(selected) >= 3 else []
        if len(matched) == 1:
            self.current_group_id = matched[0].id
            self._render_group()
            self.statusBar().showMessage(f"已从阵容码导入 {len(selected)} 个合奏弈子，并直接给出第 {matched[0].id} 套推荐。")
            return
        self._show_right_hint("已导入合奏弈子，确认后按确定。")
        self.statusBar().showMessage(f"已从阵容码导入 {len(selected)} 个合奏弈子，确认后按确定。")

    def _confirm_selection(self) -> None:
        if len(self.selected_keys) < 3:
            QMessageBox.information(self, "提示", "至少选 3 个")
            return
        matched = self.catalog.match_groups(self.selected_keys)
        if not matched:
            QMessageBox.information(self, "提示", "没有匹配的合奏组合")
            self.current_group_id = 0
            self._show_right_hint("没有匹配的合奏组合，请重新点选。")
            return
        if len(matched) == 1:
            self.current_group_id = matched[0].id
            self._render_group()
            return
        self.current_group_id = 0
        self._render_candidates(matched)

    def _render_unlocks(self) -> None:
        self._clear_right()
        query = self._unlock_query()
        reason = required_blocked_reason(self.catalog, self.selected_keys, query)
        if reason:
            hint = QLabel(reason)
            hint.setObjectName("muted")
            hint.setWordWrap(True)
            self.right.addWidget(hint)
            self.right.addStretch()
            self._fit_scroll_host(self.collab_right_host, self.right)
            self._reset_collab_scroll()
            if self.stack.currentIndex() == 1:
                self.statusBar().showMessage(reason)
            return
        lineups = find_unlock_lineups(self.catalog, self.selected_keys, query)
        heading = QLabel(f"找到 {len(lineups)} 套解锁卡组" if lineups else "当前条件下未找到解锁卡组")
        heading.setStyleSheet("font-size: 18px; font-weight: 700;")
        self.right.addWidget(heading)
        collab_keys = self.catalog.all_collab_keys()
        for lineup in lineups:
            units = [self.catalog.units[key] for key in lineup.unit_keys if key in self.catalog.units]
            card = BoardCard()
            card.enable_trait_fold()
            card.show_board(
                self.catalog,
                "",
                lineup.unit_keys,
                default_stars(units, False),
                "",
                collab_keys,
                portrait_size=56,
                emblems=query.emblems,
            )
            card.expanded_changed.connect(self._refit_collab_right)
            self.right.addWidget(card)
        self.right.addStretch()
        self._fit_scroll_host(self.collab_right_host, self.right)
        self._reset_collab_scroll()
        if self.stack.currentIndex() == 1:
            self.statusBar().showMessage(heading.text())

    def _show_right_hint(self, text: str) -> None:
        self._clear_right()
        hint = QLabel(text)
        hint.setObjectName("muted")
        hint.setWordWrap(True)
        self.right.addWidget(hint)
        self.right.addStretch()
        self._fit_scroll_host(self.collab_right_host, self.right)
        self._reset_collab_scroll()

    def _render_candidates(self, groups) -> None:
        self._clear_right()
        heading = QLabel("匹配到多套合奏，请再选一次")
        heading.setStyleSheet("font-size: 18px; font-weight: 700;")
        self.right.addWidget(heading)
        for group in groups:
            button = QPushButton("、".join(group.names))
            button.setObjectName("ghost")
            button.clicked.connect(lambda _checked=False, group_id=group.id: self._choose_group(group_id))
            self.right.addWidget(button)
        self.right.addStretch()
        self._fit_scroll_host(self.collab_right_host, self.right)

    def _choose_group(self, group_id: int) -> None:
        self.current_group_id = group_id
        self._render_group()

    def _clear_right(self) -> None:
        while self.right.count():
            item = self.right.takeAt(0)
            widget = item.widget()
            if widget:
                widget.hide()
                widget.setParent(None)
                widget.deleteLater()

    def _same_ten_pop(self, recommended: dict | None, custom: dict | None) -> bool:
        """推荐和自定义的弈子、星级都一样时，不必重复显示自定义。"""
        if not recommended or not custom:
            return False
        left_keys = list(recommended.get("unit_keys") or [])
        right_keys = list(custom.get("unit_keys") or [])
        if sorted(left_keys) != sorted(right_keys):
            return False
        return self._board_stars(recommended) == self._board_stars(custom)

    def _board_stars(self, board: dict) -> dict:
        keys = board.get("unit_keys") or []
        stored = dict(board.get("stars") or {})
        units = [self.catalog.units[key] for key in keys if key in self.catalog.units]
        ten_pop = SONA_KEY in keys
        defaults = default_stars(units, ten_pop)
        for key, star in defaults.items():
            stored.setdefault(key, star)
        return stored

    def _ensure_boards(self, group) -> dict:
        record = group_record(self.state, group.id)
        if record:
            return record
        planned = plan_group(self.catalog, group)
        boards = []
        for board in planned:
            units = [self.catalog.units[key] for key in board.unit_keys if key in self.catalog.units]
            boards.append(
                {
                    "kind": board.kind,
                    "title": board.title,
                    "unit_keys": board.unit_keys,
                    "note": board.note,
                    "stars": default_stars(units, SONA_KEY in board.unit_keys),
                }
            )
        save_group_boards(self.state, group, boards)
        save_state(self.state)
        return group_record(self.state, group.id) or {}

    def _render_group(self) -> None:
        group = self.catalog.group(self.current_group_id)
        if group is None:
            return
        record = self._ensure_boards(group)
        self._clear_right()
        heading = QLabel(f"第 {group.id} 套  " + "、".join(group.names))
        heading.setStyleSheet("font-size: 18px; font-weight: 700;")
        self.right.addWidget(heading)
        collab_keys = self.catalog.collab_keys(group)
        boards = record.get("boards") or {}
        hide_custom = self._same_ten_pop(boards.get("endgame"), boards.get("custom"))
        for kind in ("transition", "smeech", "endgame", "custom"):
            if kind == "custom" and hide_custom:
                continue
            board = boards.get(kind)
            if not board:
                continue
            card = BoardCard()
            card.show_board(
                self.catalog,
                board.get("title") or kind,
                board.get("unit_keys") or [],
                self._board_stars(board),
                board.get("note") or "",
                collab_keys,
            )
            card.star_changed.connect(lambda key, star, kind=kind: self._change_program_star(kind, key, star))
            self.right.addWidget(card)

        own_title = QLabel("我的阵容")
        own_title.setStyleSheet("font-size: 18px; font-weight: 700; margin-top: 8px;")
        self.right.addWidget(own_title)
        add_button = QPushButton("录入阵容码")
        add_button.clicked.connect(self._add_lineup)
        self.right.addWidget(add_button, alignment=Qt.AlignmentFlag.AlignLeft)
        for lineup in user_lineups_for(self.state, group.id):
            self.right.addWidget(self._user_card(group, lineup, collab_keys))
        self.right.addStretch()
        self._fit_scroll_host(self.collab_right_host, self.right)

    def _user_card(self, group, lineup: dict, collab_keys: set[str]) -> QWidget:
        host = QWidget()
        box = QVBoxLayout(host)
        box.setContentsMargins(0, 0, 0, 0)
        keys = []
        missing = False
        try:
            for code in decode_code(lineup.get("code") or ""):
                unit = self.catalog.by_code.get(code)
                if unit is None:
                    missing = True
                else:
                    keys.append(unit.key)
        except ValueError:
            missing = True
        card = BoardCard()
        note = "自己录入的阵容，版本更新不会删除。"
        if missing:
            note += " 有编号对不上当前数据。"
        units = [self.catalog.units[key] for key in keys if key in self.catalog.units]
        stars = dict(lineup.get("stars") or {})
        for key, star in default_stars(units, SONA_KEY in keys).items():
            stars.setdefault(key, star)
        card.show_board(
            self.catalog,
            lineup.get("title") or "我的阵容",
            keys,
            stars,
            note,
            collab_keys,
            stored_code=lineup.get("code") or "",
        )
        card.star_changed.connect(lambda key, star, lineup_id=lineup["id"]: self._change_user_star(lineup_id, key, star))
        actions = QHBoxLayout()
        edit_button = QPushButton("修改")
        edit_button.setObjectName("ghost")
        delete_button = QPushButton("删除")
        delete_button.setObjectName("ghost")
        edit_button.clicked.connect(lambda: self._edit_lineup(lineup["id"]))
        delete_button.clicked.connect(lambda: self._delete_lineup(lineup["id"]))
        actions.addWidget(edit_button)
        actions.addWidget(delete_button)
        actions.addStretch()
        box.addWidget(card)
        box.addLayout(actions)
        return host

    def _change_program_star(self, kind: str, key: str, star: int) -> None:
        record = group_record(self.state, self.current_group_id)
        if not record:
            return
        board = record["boards"][kind]
        board.setdefault("stars", {})[key] = star
        save_state(self.state)
        self._render_group()

    def _change_user_star(self, lineup_id: str, key: str, star: int) -> None:
        lineup = find_user_lineup(self.state, lineup_id)
        if not lineup:
            return
        lineup.setdefault("stars", {})[key] = star
        save_state(self.state)
        self._render_group()

    def _add_lineup(self) -> None:
        if not self.current_group_id:
            return
        dialog = LineupDialog(self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        title, code = dialog.values()
        try:
            decode_code(code)
        except ValueError as exc:
            QMessageBox.warning(self, "阵容码无效", str(exc))
            return
        self.state.setdefault("user_lineups", []).append(new_user_lineup(self.current_group_id, title, code))
        save_state(self.state)
        self._render_group()

    def _edit_lineup(self, lineup_id: str) -> None:
        lineup = find_user_lineup(self.state, lineup_id)
        if not lineup:
            return
        dialog = LineupDialog(self, lineup.get("title") or "", lineup.get("code") or "")
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        title, code = dialog.values()
        try:
            decode_code(code)
        except ValueError as exc:
            QMessageBox.warning(self, "阵容码无效", str(exc))
            return
        lineup["title"] = title
        lineup["code"] = code
        save_state(self.state)
        self._render_group()

    def _delete_lineup(self, lineup_id: str) -> None:
        answer = QMessageBox.question(self, "删除阵容", "删除这条自己录入的阵容？")
        if answer != QMessageBox.StandardButton.Yes:
            return
        self.state["user_lineups"] = [item for item in self.state.get("user_lineups") or [] if item.get("id") != lineup_id]
        save_state(self.state)
        self._render_group()

    def _start_update(self) -> None:
        self.update_action.setEnabled(False)
        self.statusBar().showMessage("正在从官网更新数据…")
        self.worker = UpdateWorker()
        self.worker.finished_ok.connect(self._update_done)
        self.worker.failed.connect(self._update_failed)
        self.worker.start()

    def _update_done(self, message: str) -> None:
        self.update_action.setEnabled(True)
        self.catalog = load_catalog()
        apply_strong_low_cost_stamp(self.catalog, self.state)
        apply_preset_overlay(self.catalog, self.state)
        removed = drop_invalid_program_records(self.catalog, self.state)
        save_state(self.state)
        self.selected_keys = [key for key in self.selected_keys if key in self.catalog.units]
        self.preset_cache = {}
        self.artifact_board.set_catalog(self.catalog)
        self._fill_picker()
        self._fill_preset_list()
        self._refresh_selection_view()
        extra = f" 已清除 {len(removed)} 套失效的程序推荐。" if removed else ""
        self.statusBar().showMessage(message + extra)
        if self.current_group_id:
            self._render_group()
        if self.current_preset_id and self.stack.currentIndex() == 3:
            self._render_preset_detail()

    def _update_failed(self, message: str) -> None:
        self.update_action.setEnabled(True)
        QMessageBox.warning(self, "更新失败", message)
        self.statusBar().showMessage("更新失败，仍使用当前数据。")


def main() -> None:
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setStyleSheet(STYLE)
    window = MainWindow()
    window.show()
    sys.exit(app.exec())
