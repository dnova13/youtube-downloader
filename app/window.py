"""앱 화면."""
import threading
from pathlib import Path

from PySide6.QtCore import QObject, QRunnable, Qt, QThreadPool, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QGuiApplication
from PySide6.QtWidgets import (
    QButtonGroup, QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFrame, QGridLayout, QHBoxLayout, QLabel,
    QLineEdit, QMessageBox, QProgressBar, QPushButton, QScrollArea, QStackedWidget, QVBoxLayout, QWidget,
)

from app import engine, release
from app.downloader import (
    DownloadCancelled, Item, Link, Options, Progress, UserError, download, fetch_items, parse_link,
)
from app.paths import VERSION
from app.settings import Settings, default_download_dir

PARALLEL = 3  # 더 늘리면 유튜브가 요청을 막기 쉽다

STYLE = """
#row { border: 1px solid palette(mid); border-radius: 8px; }
#title { font-weight: 600; }
#empty { color: palette(placeholder-text); }
#mode { padding: 6px 18px; border: 1px solid palette(mid); border-radius: 6px; }
#mode:checked { background: #c4302b; color: white; border-color: #c4302b; }
#mode:focus { border: 2px solid palette(highlight); }
#go { padding: 7px 20px; border: 2px solid #c4302b; border-radius: 6px;
      background: #c4302b; color: white; font-weight: 600; }
#go:hover { background: #a82824; }
#go:focus { border-color: palette(highlight); }
#go:disabled { background: palette(mid); border-color: palette(mid); }
#link { padding: 7px; }
"""


class _Signals(QObject):
    progress = Signal(object)
    done = Signal(object)
    failed = Signal(str)
    cancelled = Signal()


class Task(QRunnable):
    """뒤에서 돌릴 일. 결과는 신호로 화면에 알린다."""

    def __init__(self, work):
        super().__init__()
        self.setAutoDelete(False)
        self.work = work
        self.signals = _Signals()

    def run(self):
        try:
            result = self.work(self.signals.progress.emit)
        except DownloadCancelled:
            self.signals.cancelled.emit()
        except UserError as error:
            self.signals.failed.emit(str(error))
        except Exception as error:
            self.signals.failed.emit(f"예상하지 못한 오류입니다: {error}")
        else:
            self.signals.done.emit(result)


class ElidedLabel(QLabel):
    """긴 글은 창 너비에 맞춰 줄이고, 전체는 마우스를 올리면 보여 준다."""

    def __init__(self, text=""):
        super().__init__()
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setMinimumWidth(60)
        self.set_full(text)

    def set_full(self, text):
        self.full = text
        self.setToolTip(text)
        self._fit()

    def _fit(self):
        self.setText(self.fontMetrics().elidedText(self.full, Qt.TextElideMode.ElideRight, self.width()))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._fit()

    def minimumSizeHint(self):
        size = super().minimumSizeHint()
        size.setWidth(60)
        return size


class Row(QFrame):
    """목록의 영상 하나."""
    changed = Signal()

    def __init__(self, item: Item, options: Options, pool: QThreadPool):
        super().__init__(objectName="row")
        self.item, self.options, self.pool = item, options, pool
        self.state, self.path = "waiting", None
        kind = "영상" if options.mode == "video" else "음성"
        self.title = ElidedLabel(item.prefix + item.title)
        self.title.setObjectName("title")
        self.status = ElidedLabel()
        self.where = f"{kind} · {item.folder}" if item.folder else kind
        self.bar = QProgressBar(textVisible=False, maximumHeight=6)
        self.button = QPushButton()
        self.button.clicked.connect(self._click)
        grid = QGridLayout(self)
        grid.setContentsMargins(14, 10, 14, 10)
        grid.setColumnStretch(0, 1)
        grid.addWidget(self.title, 0, 0)
        grid.addWidget(self.bar, 1, 0)
        grid.addWidget(self.status, 2, 0)
        grid.addWidget(self.button, 0, 1, 3, 1, Qt.AlignmentFlag.AlignVCenter)
        self.start()

    @property
    def active(self):
        return self.state in ("waiting", "running", "stopping")

    def start(self):
        self.cancelled = threading.Event()
        item, options, cancelled = self.item, self.options, self.cancelled
        self.task = Task(lambda report: download(item, options, report, cancelled))
        self.task.signals.progress.connect(self._progress)
        self.task.signals.done.connect(self._done)
        self.task.signals.failed.connect(lambda text: self._set("failed", text))
        self.task.signals.cancelled.connect(lambda: self._set("cancelled", "취소했습니다"))
        self._set("waiting", "기다리는 중")
        self.pool.start(self.task)

    def cancel(self):
        if not self.active:
            return
        self.cancelled.set()
        if self.pool.tryTake(self.task):  # 아직 시작하지 않은 것은 바로 뺀다
            self._set("cancelled", "취소했습니다")
        else:
            self._set("stopping", "취소하는 중")

    def _click(self):
        if self.active:
            self.cancel()
        elif self.state == "done":
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.path)))
        else:
            self.start()

    def _progress(self, progress: Progress):
        if self.state == "stopping":
            return
        if self.state != "running":
            self._set("running", progress.text)
        self.status.set_full(f"{self.where} · {progress.text}")
        if progress.percent is None:
            self.bar.setRange(0, 0)
        else:
            self.bar.setRange(0, 100)
            self.bar.setValue(int(progress.percent))

    def _done(self, result):
        self.path = result.path
        self._set("done", "같은 이름의 파일이 있어서 건너뛰었습니다" if result.skipped else f"완료 · {result.path.name}")

    def _set(self, state, text):
        self.state = state
        self.status.set_full(f"{self.where} · {text}")
        self.bar.setVisible(state in ("running", "stopping"))
        self.button.setText({"done": "열기", "failed": "다시 시도", "cancelled": "다시 시도"}.get(state, "취소"))
        self.button.setEnabled(state != "stopping")
        self.changed.emit()


class SettingsDialog(QDialog):
    def __init__(self, settings: Settings, pool: QThreadPool, parent=None):
        super().__init__(parent)
        self.setWindowTitle("설정")
        self.setMinimumWidth(520)
        self.pool = pool
        self.folder = QLineEdit(str(settings.folder), readOnly=True)
        self.folder.setAccessibleName("기본 저장 위치")
        choose = QPushButton("바꾸기…")
        choose.clicked.connect(self._choose)
        reset = QPushButton("다운로드 폴더로 되돌리기")
        reset.clicked.connect(lambda: self.folder.setText(default_download_dir()))
        self.update_button = QPushButton("업데이트 확인")
        self.update_button.clicked.connect(self._update)
        self.engine_text = QLabel(f"현재 버전 {engine.current_version()}")
        self.engine_text.setWordWrap(True)
        buttons = QDialogButtonBox()
        buttons.addButton("저장", QDialogButtonBox.ButtonRole.AcceptRole)
        buttons.addButton("취소", QDialogButtonBox.ButtonRole.RejectRole)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)

        where = QHBoxLayout()
        where.addWidget(self.folder, 1)
        where.addWidget(choose)
        update = QHBoxLayout()
        update.addWidget(self.engine_text, 1)
        update.addWidget(self.update_button)
        layout = QVBoxLayout(self)
        layout.setSpacing(10)
        layout.addWidget(QLabel("<b>기본 저장 위치</b>"))
        layout.addLayout(where)
        layout.addWidget(reset, 0, Qt.AlignmentFlag.AlignLeft)
        layout.addSpacing(14)
        layout.addWidget(QLabel("<b>다운로드 엔진</b>"))
        layout.addWidget(QLabel("다운로드가 갑자기 안 되면 업데이트해 보세요."))
        layout.addLayout(update)
        layout.addSpacing(14)
        layout.addWidget(QLabel(f"앱 버전 {VERSION}" if VERSION != "0.0.0" else "앱 버전: 개발 중"))
        layout.addWidget(buttons)

    def value(self) -> str:
        """다운로드 폴더 그대로면 비워 두어, 나중에 그 폴더가 옮겨져도 따라가게 한다."""
        text = self.folder.text()
        return "" if Path(text) == Path(default_download_dir()) else text

    def _choose(self):
        if chosen := QFileDialog.getExistingDirectory(self, "저장 위치 선택", self.folder.text()):
            self.folder.setText(str(Path(chosen)))

    def _update(self):
        self.update_button.setEnabled(False)
        self.engine_text.setText("확인하는 중…")
        self.task = Task(lambda report: engine.update())
        self.task.signals.done.connect(lambda version: self._updated(
            f"{version} 버전을 받았습니다. 앱을 다시 켜면 적용됩니다." if version else "이미 최신 버전입니다."))
        self.task.signals.failed.connect(lambda text: self._updated("업데이트하지 못했습니다. 인터넷 연결을 확인해 주세요."))
        self.pool.start(self.task)

    def _updated(self, text):
        self.engine_text.setText(text)
        self.update_button.setEnabled(True)


class Window(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("YouTube Downloader")
        self.setStyleSheet(STYLE)
        self.resize(760, 560)
        self.setMinimumSize(560, 380)
        self.settings = Settings.load()
        self.pool = QThreadPool(maxThreadCount=PARALLEL)
        self.side_pool = QThreadPool(maxThreadCount=2)  # 링크 확인은 다운로드를 기다리지 않는다
        self.rows: list[Row] = []

        self.link = QLineEdit(objectName="link", placeholderText="유튜브 영상이나 재생목록 링크를 붙여넣으세요")
        self.link.setAccessibleName("유튜브 링크")
        self.link.setClearButtonEnabled(True)
        self.link.returnPressed.connect(self.add)
        paste = QPushButton("붙여넣기")
        paste.clicked.connect(self._paste)
        top = QHBoxLayout()
        top.addWidget(self.link, 1)
        top.addWidget(paste)

        self.modes = QButtonGroup(self)
        choices = QHBoxLayout()
        self.mode_buttons = {}
        for mode, text in (("video", "영상"), ("audio", "음성")):
            button = QPushButton(text, objectName="mode", checkable=True)
            button.setChecked(self.settings.mode == mode)
            self.modes.addButton(button)
            self.mode_buttons[mode] = button
            choices.addWidget(button)
        self.quality = QComboBox()
        self.quality.setAccessibleName("화질 또는 음성 형식")
        choices.addWidget(self.quality)
        choices.addStretch(1)
        self.go = QPushButton("다운로드", objectName="go")
        self.go.clicked.connect(self.add)
        choices.addWidget(self.go)
        self._fill_quality()
        self.modes.buttonClicked.connect(self._mode_changed)
        self.quality.activated.connect(self._quality_changed)

        self.message = QLabel(wordWrap=True, textFormat=Qt.TextFormat.PlainText)
        self.message.hide()

        self.list = QVBoxLayout()
        self.list.setAlignment(Qt.AlignmentFlag.AlignTop)
        inside = QWidget()
        inside.setLayout(self.list)
        scroll = QScrollArea(widgetResizable=True, frameShape=QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setWidget(inside)
        empty = QLabel("받은 영상이 여기에 나타납니다.\n재생목록은 목록 이름으로 폴더를 만들어 한꺼번에 받습니다.",
                       objectName="empty", alignment=Qt.AlignmentFlag.AlignCenter)
        self.pages = QStackedWidget()
        self.pages.addWidget(empty)
        self.pages.addWidget(scroll)

        self.summary = QLabel()
        self.stop_all = QPushButton("모두 취소")
        self.stop_all.clicked.connect(self._cancel_all)
        self.clear = QPushButton("끝난 항목 지우기")
        self.clear.clicked.connect(self._clear)
        actions = QHBoxLayout()
        actions.addWidget(self.summary, 1)
        actions.addWidget(self.stop_all)
        actions.addWidget(self.clear)

        self.folder = ElidedLabel()
        open_folder = QPushButton("폴더 열기")
        open_folder.clicked.connect(self._open_folder)
        change = QPushButton("설정")
        change.clicked.connect(self._open_settings)
        bottom = QHBoxLayout()
        bottom.addWidget(self.folder, 1)
        bottom.addWidget(open_folder)
        bottom.addWidget(change)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 16)
        layout.setSpacing(12)
        self.new_version = QPushButton()
        self.new_version.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(release.PAGE)))
        self.new_version.hide()
        layout.addWidget(self.new_version)
        layout.addLayout(top)
        layout.addLayout(choices)
        layout.addWidget(self.message)
        layout.addWidget(self.pages, 1)
        layout.addLayout(actions)
        layout.addLayout(bottom)
        self._show_folder()
        self._refresh()
        self.link.setFocus()
        self.checking = Task(lambda report: release.newer_version())
        self.checking.signals.done.connect(self._show_new_version)
        self.side_pool.start(self.checking)

    def _show_new_version(self, version):
        if version:
            self.new_version.setText(f"새 버전 {version}이 나왔습니다. 눌러서 받기")
            self.new_version.show()

    # 입력

    def _paste(self):
        self.link.setText(QGuiApplication.clipboard().text().strip())
        self.link.setFocus()

    def _fill_quality(self):
        self.quality.clear()
        if self.settings.mode == "video":
            choices = (("최고 화질", "best"), ("1080p", "1080"), ("720p", "720"), ("480p", "480"))
            current = self.settings.quality
        else:
            choices = (
                ("MP3 320kbps", "mp3-320"), ("MP3 192kbps", "mp3"), ("MP3 128kbps", "mp3-128"),
                ("M4A · 원본 그대로", "m4a"), ("Opus · 원본 그대로", "opus"), ("FLAC · 무손실 변환", "flac"),
            )
            current = self.settings.audio_format
        for text, value in choices:
            self.quality.addItem(text, value)
        self.quality.setCurrentIndex(self.quality.findData(current))
        self.quality.setToolTip("" if self.settings.mode == "video" else
                                "유튜브 음성은 이미 압축되어 있어 FLAC이나 MP3 320kbps로 받아도 원본보다 좋아지지 않습니다.\n"
                                "원본 그대로 받으면 음질이 떨어지지 않고 용량도 작습니다.")

    def _mode_changed(self, button):
        self.settings.mode = "video" if button is self.mode_buttons["video"] else "audio"
        self._fill_quality()
        self._save()

    def _quality_changed(self):
        if self.settings.mode == "video":
            self.settings.quality = self.quality.currentData()
        else:
            self.settings.audio_format = self.quality.currentData()
        self._save()

    def _save(self):
        try:
            self.settings.save()
        except OSError:
            self._say("설정을 저장하지 못했습니다.")

    def _say(self, text):
        self.message.setText(text)
        self.message.setVisible(bool(text))

    # 다운로드

    def add(self):
        if not self.go.isEnabled():
            return
        try:
            link = parse_link(self.link.text())
        except UserError as error:
            self._say(str(error))
            return
        whole = True
        if link.video_id and link.playlist_id:
            whole = self._ask_playlist()
            if whole is None:
                return
        self._load(link, whole)

    def _ask_playlist(self) -> bool | None:
        box = QMessageBox(QMessageBox.Icon.Question, "재생목록 링크",
                          "이 영상은 재생목록에 들어 있습니다. 무엇을 받을까요?", parent=self)
        whole = box.addButton("재생목록 전체", QMessageBox.ButtonRole.AcceptRole)
        one = box.addButton("이 영상만", QMessageBox.ButtonRole.AcceptRole)
        box.addButton("취소", QMessageBox.ButtonRole.RejectRole)
        box.exec()
        return {whole: True, one: False}.get(box.clickedButton())

    def _load(self, link: Link, whole: bool):
        # 확인하는 동안 설정을 바꿔도 누른 순간의 선택으로 받는다
        options = Options(self.settings.folder, self.settings.mode, self.settings.quality, self.settings.audio_format)
        self.go.setEnabled(False)
        self._say("링크를 확인하는 중…")
        self.loading = Task(lambda report: fetch_items(link, whole))
        self.loading.signals.done.connect(lambda items: self._loaded(items, options))
        self.loading.signals.failed.connect(self._load_failed)
        self.side_pool.start(self.loading)

    def _load_failed(self, text):
        self.go.setEnabled(True)
        self._say(text)

    def _loaded(self, items, options):
        self.go.setEnabled(True)
        self.link.clear()
        self._say(f"‘{items[0].folder}’ 재생목록에서 {len(items)}개를 받습니다." if items[0].folder else "")
        for item in items:
            row = Row(item, options, self.pool)
            row.changed.connect(self._refresh)
            self.rows.append(row)
            self.list.addWidget(row)
        self._refresh()

    def _cancel_all(self):
        for row in self.rows:
            row.cancel()

    def _clear(self):
        for row in [row for row in self.rows if not row.active]:
            self.rows.remove(row)
            self.list.removeWidget(row)
            row.deleteLater()
        self._refresh()

    def _refresh(self):
        states = [row.state for row in self.rows]
        active = sum(row.active for row in self.rows)
        self.pages.setCurrentIndex(1 if states else 0)
        text = f"전체 {len(states)}개 · 완료 {states.count('done')}개" if states else ""
        if failed := states.count("failed"):
            text += f" · 실패 {failed}개"
        self.summary.setText(text)
        self.stop_all.setVisible(active > 0)
        self.clear.setVisible(active < len(states))

    # 저장 위치와 설정

    def _show_folder(self):
        self.folder.set_full(f"저장 위치: {self.settings.folder}")

    def _open_folder(self):
        folder = self.settings.folder
        if not folder.is_dir():
            self._say("저장 위치 폴더가 없습니다. 설정에서 위치를 확인해 주세요.")
            return
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))

    def _open_settings(self):
        dialog = SettingsDialog(self.settings, self.side_pool, self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.settings.download_dir = dialog.value()
            self._save()
            self._show_folder()

    def closeEvent(self, event):
        active = [row for row in self.rows if row.active]
        if active:
            box = QMessageBox(QMessageBox.Icon.Question, "앱 끝내기",
                              f"{len(active)}개를 아직 받는 중입니다. 취소하고 끝낼까요?", parent=self)
            quit_button = box.addButton("취소하고 끝내기", QMessageBox.ButtonRole.DestructiveRole)
            box.addButton("계속 받기", QMessageBox.ButtonRole.RejectRole)
            box.exec()
            if box.clickedButton() is not quit_button:
                event.ignore()
                return
            self._cancel_all()
            self.pool.waitForDone(8000)  # 받다 만 임시 폴더를 지울 시간을 준다
        event.accept()
