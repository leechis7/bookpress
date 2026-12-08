"""Native Qt desktop interface. Each book runs in a separate Python process."""

import json
import os
import sys
from pathlib import Path

from PyQt6.QtCore import QPointF, QProcess, QProcessEnvironment, QRectF, Qt, QUrl
from PyQt6.QtGui import QColor, QDesktopServices, QFont, QPainter, QPen, QPolygonF
from PyQt6.QtWidgets import (
    QApplication, QButtonGroup, QFileDialog, QFrame, QHBoxLayout, QHeaderView,
    QLabel, QMessageBox, QPushButton, QStackedWidget, QTreeWidget,
    QTreeWidgetItem, QVBoxLayout, QWidget,
)

ROOT = Path(__file__).resolve().parent.parent
if __package__ == "bookpress":
    from .profiles import DEFAULT_MODE, PROFILES
    from .runtime import worker_command
else:  # Calibre's bundled Qt is also usable without installing PyQt6.
    sys.path.insert(0, str(ROOT))
    from bookpress.profiles import DEFAULT_MODE, PROFILES
    from bookpress.runtime import worker_command

TEAL = "#086857"
INK = "#172e2c"
MUTED = "#5d706e"
CENTER = Qt.AlignmentFlag.AlignCenter
STYLE = """
QWidget { color: #172e2c; font-size: 14px; }
QWidget#window { background: #fafbf9; }
QLabel#brand { font-size: 25px; font-weight: 800; }
QLabel#section { font-size: 16px; font-weight: 700; }
QLabel#quiet { color: #5d706e; font-size: 13px; }
QLabel#prompt { font-size: 19px; font-weight: 700; }
QPushButton { padding: 8px 15px; background: white; border: 1px solid #cddad5;
              border-radius: 8px; font-weight: 600; }
QPushButton:hover { background: #edf5f1; border-color: #80b4a7; }
QPushButton:focus { border: 2px solid #168773; }
QPushButton:disabled { color: #92a39e; border-color: #dee6e2; }
QPushButton#primary { background: #086857; color: white; border: none; padding: 12px 25px; }
QPushButton#primary:hover { background: #075749; }
QPushButton#primary:disabled { background: #dbe6e2; color: #72847e; }
QPushButton#plain { color: #086857; background: transparent; border: 0; padding: 6px; }
QPushButton#plain:hover { background: #e8f2ed; }
QFrame#drop { background: #f0f7f3; border: 2px dashed #a1c5b8; border-radius: 15px; }
QTreeWidget { background: white; border: 1px solid #dae4df; border-radius: 10px;
              outline: none; selection-background-color: #dfefe7; selection-color: #172e2c; }
QTreeWidget::item { padding: 9px 5px; }
QHeaderView::section { background: #edf3f0; color: #506761; border: none;
                       font-weight: 600; padding: 8px 6px; font-size: 13px; }
QFrame#rule { background: #dae4df; max-height: 1px; }
QToolTip { background-color: #172e2c; color: white; padding: 5px; }
"""


def label(text, style="quiet"):
    widget = QLabel(text)
    widget.setTextFormat(Qt.TextFormat.PlainText)
    widget.setObjectName(style)
    return widget


def button(text, action, style=""):
    widget = QPushButton(text)
    widget.setObjectName(style)
    widget.setCursor(Qt.CursorShape.PointingHandCursor)
    widget.clicked.connect(action)
    return widget


def size_text(n):
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:,.0f} B" if unit == "B" else f"{n:,.1f} {unit}"
        n /= 1024


class BookArt(QWidget):
    """Three clothbound books drawn at the screen's native resolution."""

    def __init__(self, small=False):
        super().__init__()
        width, height = (37, 37) if small else (108, 80)
        self.setFixedSize(width, height)
        self.small = small

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        if self.small:
            p.setBrush(QColor(TEAL))
            p.drawRoundedRect(0, 0, 37, 37, 10, 10)
            for x, color, angle in [(8, "#ffffff", 0), (15, "#b1decb", 0), (25, "#f9bf60", -14)]:
                p.save()
                p.translate(x, 28)
                p.rotate(angle)
                p.setBrush(QColor(color))
                p.drawRoundedRect(0, -19, 5, 19, 1, 1)
                p.restore()
            return
        p.setBrush(QColor("#d5e7de"))
        p.drawEllipse(QRectF(4, 64, 100, 10))
        for x, y, width, color, reverse in [
            (12, 49, 83, "#185b51", False), (20, 32, 77, "#e2a445", True),
            (11, 15, 79, "#29987f", False),
        ]:
            p.save()
            if reverse:
                p.translate(x * 2 + width, 0)
                p.scale(-1, 1)
            p.setBrush(QColor(color))
            p.drawRoundedRect(x, y, width, 18, 7, 7)
            p.drawRect(x + width - 10, y, 10, 18)
            p.setBrush(QColor("#fffaf0"))
            p.drawRoundedRect(x + 9, y + 3, width - 10, 12, 4, 4)
            p.setBrush(QColor("#e2ddd0"))
            p.drawRect(x + 13, y + 9, width - 16, 1)
            p.restore()
        p.setBrush(QColor("#e67d55"))
        p.drawPolygon(QPolygonF([QPointF(x, y) for x, y in
                                 [(63, 23), (73, 23), (73, 41), (68, 37), (63, 41)]]))


class ModeButton(QPushButton):
    def __init__(self, mode):
        super().__init__()
        self.profile = PROFILES[mode]
        self.setAccessibleName(self.profile.label)
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMinimumSize(146, 85)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if not self.isEnabled():
            p.setOpacity(.65)
        active = self.isChecked()
        accent = active or self.hasFocus()
        p.setPen(QPen(QColor(TEAL if accent else "#d4dfda"), 2 if accent else 1))
        p.setBrush(QColor("#e6f4ed" if active else "#f0f6f3" if self.underMouse() else "#ffffff"))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 11, 11)
        p.setPen(QPen(QColor(TEAL if active else "#aabbb5"), 1.5))
        center = QPointF(self.width() - 22, 26)
        p.drawEllipse(center, 7, 7)
        if active:
            p.setBrush(QColor(TEAL))
            p.drawEllipse(center, 3.5, 3.5)
        font = p.font()
        font.setPixelSize(16)
        font.setBold(True)
        p.setFont(font)
        p.setPen(QColor(TEAL if active else INK))
        p.drawText(15, 32, self.profile.label)
        font.setPixelSize(13)
        font.setBold(False)
        p.setFont(font)
        p.setPen(QColor(MUTED))
        p.drawText(15, 61, self.profile.caption)


class Window(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Bookpress · 전자책 압축")
        self.setObjectName("window")
        self.setAcceptDrops(True)
        self.resize(794, 660)
        self.setMinimumSize(734, 625)
        self.books = []
        self.output_dir = None
        self.busy = False
        self.stop_requested = False
        self.process = QProcess(self)
        self.process.readyReadStandardOutput.connect(self.read_events)
        self.process.finished.connect(self.finished)
        self.process.errorOccurred.connect(self.process_error)
        self.process.setWorkingDirectory(str(ROOT))
        env = QProcessEnvironment.systemEnvironment()
        if not getattr(sys, "frozen", False) and "calibre" in sys.executable.lower():
            env.remove("LD_LIBRARY_PATH")
            env.remove("PYTHONHOME")
        env.insert("PYTHONDONTWRITEBYTECODE", "1")
        self.process.setProcessEnvironment(env)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(32, 25, 32, 25)
        layout.setSpacing(15)
        header = QHBoxLayout()
        header.setSpacing(12)
        header.addWidget(BookArt(small=True))
        header.addWidget(label("Bookpress", "brand"))
        header.addStretch()
        header.addWidget(label("PDF  ·  EPUB   전자책 압축"))
        layout.addLayout(header)
        self.stack = QStackedWidget()
        drop = QFrame()
        drop.setObjectName("drop")
        box = QVBoxLayout(drop)
        box.setSpacing(10)
        box.addStretch()
        box.addWidget(BookArt(), alignment=CENTER)
        box.addWidget(label("여기에 전자책을 끌어다 놓으세요", "prompt"), alignment=CENTER)
        box.addWidget(label("PDF와 EPUB을 한 번에 여러 권 선택할 수 있어요."), alignment=CENTER)
        box.addSpacing(4)
        box.addWidget(button("파일 선택", self.pick, "primary"), alignment=CENTER)
        box.addStretch()
        self.stack.addWidget(drop)
        queue = QWidget()
        listing = QVBoxLayout(queue)
        listing.setContentsMargins(0, 0, 0, 0)
        tools = QHBoxLayout()
        self.count = label("", "section")
        tools.addWidget(self.count)
        tools.addStretch()
        self.remove = button("선택 삭제", self.remove_selected, "plain")
        self.clear = button("전체 비우기", self.clear_books, "plain")
        self.add = button("+  파일 추가", self.pick)
        for btn in (self.remove, self.clear, self.add):
            tools.addWidget(btn)
        listing.addLayout(tools)
        self.table = QTreeWidget()
        self.table.setColumnCount(4)
        self.table.setHeaderLabels(["파일 이름", "원본 용량", "압축 후", "상태"])
        self.table.setRootIsDecorated(False)
        self.table.setSelectionMode(QTreeWidget.SelectionMode.ExtendedSelection)
        self.table.setAcceptDrops(False)
        self.table.header().setStretchLastSection(False)
        self.table.header().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for column, width in [(1, 112), (2, 112), (3, 143)]:
            self.table.setColumnWidth(column, width)
        self.table.itemDoubleClicked.connect(self.open_result)
        self.table.itemSelectionChanged.connect(self.update_remove)
        listing.addWidget(self.table)
        self.stack.addWidget(queue)
        layout.addWidget(self.stack, 1)
        modes = QHBoxLayout()
        modes.addWidget(label("압축 방식", "section"))
        modes.addStretch()
        self.info = label("")
        modes.addWidget(self.info)
        layout.addSpacing(4)
        layout.addLayout(modes)
        options = QHBoxLayout()
        options.setSpacing(10)
        self.group = QButtonGroup(self)
        self.modes = {}
        for mode in PROFILES:
            option = ModeButton(mode)
            self.group.addButton(option)
            options.addWidget(option, 1)
            self.modes[mode] = option
            option.clicked.connect(self.update_mode)
        self.modes[DEFAULT_MODE].setChecked(True)
        layout.addLayout(options)
        location = QHBoxLayout()
        location.addWidget(label("저장 위치", "section"))
        location.addSpacing(10)
        self.folder = label("각 원본 파일과 같은 폴더")
        self.folder.setMinimumWidth(0)
        location.addWidget(self.folder, 1)
        self.reset = button("기본 위치", self.reset_folder, "plain")
        self.reset.hide()
        self.choose = button("폴더 변경", self.choose_folder)
        location.addWidget(self.reset)
        location.addWidget(self.choose)
        layout.addLayout(location)
        rule = QFrame()
        rule.setObjectName("rule")
        rule.setFixedHeight(1)
        layout.addWidget(rule)
        bottom = QHBoxLayout()
        self.status = label("원본을 보존하고 용량이 줄어든 파일만 저장합니다.")
        self.status.setWordWrap(True)
        bottom.addWidget(self.status, 1)
        self.open_folder = button("결과 폴더 열기", self.reveal)
        self.open_folder.hide()
        bottom.addWidget(self.open_folder)
        self.start = button("압축 시작", self.start_or_stop, "primary")
        self.start.setMinimumWidth(136)
        self.start.setEnabled(False)
        bottom.addWidget(self.start)
        layout.addLayout(bottom)
        self.update_mode()

    def update_mode(self):
        self.mode = next(key for key, btn in self.modes.items() if btn.isChecked())
        profile = PROFILES[self.mode]
        self.info.setText(
            f"PDF 목표 {profile.dpi} dpi   ·   EPUB 이미지 긴 변 {profile.long_edge:,} px"
            if profile.dpi else "이미지 재인코딩 없이 파일 구조만 최적화"
        )

    def pick(self):
        files, _ = QFileDialog.getOpenFileNames(self, "전자책 선택", "", "전자책 (*.pdf *.epub *.PDF *.EPUB)")
        self.add_files(files)

    def dragEnterEvent(self, event):
        if not self.busy and event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event):
        if not self.busy:
            self.add_files([url.toLocalFile() for url in event.mimeData().urls()])
            event.acceptProposedAction()

    def add_files(self, files):
        skipped = 0
        for filename in files:
            path = Path(filename).absolute()
            if path in self.books:
                continue
            if path.suffix.lower() not in {".pdf", ".epub"} or not path.is_file():
                skipped += 1
                continue
            self.books.append(path)
            row = QTreeWidgetItem([path.name, size_text(path.stat().st_size), "—", "대기 중"])
            row.setToolTip(0, str(path))
            self.table.addTopLevelItem(row)
        self.refresh()
        if skipped:
            self.status.setText(f"지원하지 않는 파일 {skipped}개를 건너뛰었습니다.")

    def update_remove(self):
        self.remove.setEnabled(not self.busy and bool(self.table.selectedItems()))

    def remove_selected(self):
        for row in self.table.selectedItems():
            index = self.table.indexOfTopLevelItem(row)
            self.table.takeTopLevelItem(index)
            self.books.pop(index)
        self.refresh()

    def clear_books(self):
        self.books.clear()
        self.table.clear()
        self.refresh()

    def refresh(self):
        self.count.setText(f"선택한 전자책  {len(self.books)}권")
        self.stack.setCurrentIndex(int(bool(self.books)))
        self.start.setEnabled(bool(self.books))
        self.start.setText("압축 시작")
        self.open_folder.hide()
        self.status.setText("원본을 보존하고 용량이 줄어든 파일만 저장합니다.")
        self.update_remove()

    def choose_folder(self):
        folder = QFileDialog.getExistingDirectory(self, "저장할 폴더 선택")
        if folder:
            self.output_dir = Path(folder)
            self.folder.setToolTip(folder)
            self.folder.setText(self.folder.fontMetrics().elidedText(
                folder, Qt.TextElideMode.ElideMiddle, 330))
            self.reset.show()

    def reset_folder(self):
        self.output_dir = None
        self.folder.setText("각 원본 파일과 같은 폴더")
        self.folder.setToolTip("")
        self.reset.hide()

    def open_result(self, row, column):
        path = row.data(0, Qt.ItemDataRole.UserRole)
        if path:
            QDesktopServices.openUrl(QUrl.fromLocalFile(path))

    def reveal(self):
        row = self.table.currentItem()
        path = row.data(0, Qt.ItemDataRole.UserRole) if row else None
        folder = Path(path).parent if path else self.last_output.parent
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))

    def set_busy(self, value):
        self.busy = value
        for widget in [self.add, self.clear, self.reset, self.choose, *self.modes.values()]:
            widget.setEnabled(not value)
        self.update_remove()
        self.start.setEnabled(True)
        self.start.setText("현재 파일 후 중지" if value else "다시 압축")

    def start_or_stop(self):
        if self.busy:
            self.stop_requested = True
            self.start.setText("중지 예정")
            self.start.setEnabled(False)
            return
        self.set_busy(True)
        self.stop_requested = False
        self.index = self.saved = self.errors = self.savings = 0
        self.open_folder.hide()
        for i in range(len(self.books)):
            row = self.table.topLevelItem(i)
            row.setText(2, "—")
            row.setText(3, "대기 중")
            row.setForeground(3, QColor(MUTED))
            row.setToolTip(3, "")
            row.setData(0, Qt.ItemDataRole.UserRole, None)
        self.run_next()

    def run_next(self):
        if self.index == len(self.books) or self.stop_requested:
            skipped = self.index - self.saved - self.errors
            summary = f"{self.saved}권 저장  ·  {size_text(self.savings)} 절감"
            if skipped:
                summary += f"  ·  원본 유지 {skipped}권"
            if self.errors:
                summary += f"  ·  오류 {self.errors}권"
            if self.index < len(self.books):
                summary += "  ·  중지됨"
            if self.errors == 1 and len(self.books) == 1:
                summary = self.row.toolTip(3)
            self.status.setText(summary)
            self.open_folder.setVisible(bool(self.saved))
            self.set_busy(False)
            return
        self.status.setText(f"{self.index + 1} / {len(self.books)}권  ·  {PROFILES[self.mode].label} 중")
        self.row = self.table.topLevelItem(self.index)
        self.table.scrollToItem(self.row)
        self.row.setText(3, "압축 중")
        self.result = {}
        program, args = worker_command()
        args.extend(["--events", "--mode", self.mode])
        if self.output_dir:
            args.extend(["-o", str(self.output_dir)])
        args.append(str(self.books[self.index]))
        self.process.start(program, args)

    def read_events(self):
        while self.process.canReadLine():
            line = bytes(self.process.readLine())
            try:
                data = json.loads(line)
            except (ValueError, UnicodeError):
                continue
            if "progress" in data:
                self.row.setText(3, f"압축 중  {data['progress']}%")
            else:
                self.result = data

    def process_error(self, error):
        if error == QProcess.ProcessError.FailedToStart:
            self.result = {"error": "압축 엔진을 시작할 수 없습니다."}
            self.stop_requested = True
            self.finished()

    def finished(self, *args):
        self.read_events()
        detail = bytes(self.process.readAllStandardError()).decode(errors="replace").strip()
        result = self.result
        if "path" not in result:
            message = result.get("error") or detail or "압축 엔진이 중단되었습니다."
            self.row.setText(3, "오류 · " + message)
            self.row.setToolTip(3, message)
            self.row.setForeground(3, QColor("#b1422e"))
            self.errors += 1
        else:
            self.row.setText(1, size_text(result["before"]))
            self.row.setText(2, size_text(result["after"]))
            if result["path"]:
                self.last_output = Path(result["path"])
                self.row.setData(0, Qt.ItemDataRole.UserRole, result["path"])
                self.row.setText(3, f"{result['reduction']:.1f}% 절감")
                self.row.setToolTip(3, result["path"] + "\n두 번 클릭하면 파일을 엽니다.")
                self.row.setForeground(3, QColor(TEAL))
                self.saved += 1
                self.savings += result["before"] - result["after"]
            else:
                self.row.setText(3, "원본 유지")
                self.row.setToolTip(3, "용량이 줄지 않아 사본을 저장하지 않았습니다.")
        self.index += 1
        self.run_next()

    def closeEvent(self, event):
        if self.busy:
            event.ignore()
            QMessageBox.information(self, "압축 중", "현재 파일의 압축이 끝나면 창을 닫을 수 있습니다.")
        else:
            event.accept()


def launch():
    app = QApplication.instance() or QApplication(sys.argv)
    app.setStyle("Fusion")
    font = QFont()
    font.setFamilies(["NanumSquare Neo", "Noto Sans CJK KR", "Malgun Gothic", "Apple SD Gothic Neo", "Sans Serif"])
    app.setFont(font)
    app.setStyleSheet(STYLE)
    window = Window()
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(launch())
