from functools import partial
from pathlib import Path

from calibre.gui2 import Dispatcher, error_dialog, gprefs, info_dialog
from calibre.gui2.actions import InterfaceAction
from calibre.gui2.threaded_jobs import ThreadedJob
from calibre.utils.config import JSONConfig
from qt.core import QFileDialog, QInputDialog, QModelIndex

from .engine import SUPPORTED_FORMATS
from .engine.profiles import DEFAULT_MODE, PROFILES
from .worker import DEFAULT_MINIMUM_SAVINGS, export_books


SAVE_TO_FOLDER = "폴더에 사본 저장"
REPLACE_IN_LIBRARY = "서재 파일 교체 (원본 백업)"
REPLACE_WITH_FOLDER_BACKUP = "서재 파일 교체 (원본을 다른 폴더에 저장)"
SUPPORTED_LABEL = "·".join(SUPPORTED_FORMATS)


class BookpressAction(InterfaceAction):
    name = "Bookpress"
    action_spec = ("Bookpress로 압축", "save.png", f"선택한 {SUPPORTED_LABEL} 압축", None)
    dont_add_to = frozenset({"toolbar-device", "context-menu-device", "menubar-device"})

    def genesis(self):
        self.qaction.triggered.connect(self.compress_selection)
        self.add_initial_locations()

    def add_initial_locations(self):
        settings = JSONConfig("plugins/bookpress")
        if settings.get("initial_locations_added", False):
            return

        # Calibre builds its toolbars and book menus after action genesis.
        for location in ("toolbar", "context-menu"):
            key = f"action-layout-{location}"
            layout = tuple(gprefs[key])
            if self.name not in layout:
                gprefs[key] = (*layout, self.name)
        settings["initial_locations_added"] = True

    def location_selected(self, loc):
        self.qaction.setEnabled(loc == "library")

    def compress_selection(self):
        db = self.gui.current_db.new_api
        selected = tuple(self.gui.library_view.get_selected_ids())
        books = [(book_id, db.field_for("title", book_id) or str(book_id), fmt)
                 for book_id in selected for fmt in SUPPORTED_FORMATS if db.has_format(book_id, fmt)]
        if not books:
            info_dialog(self.gui, "Bookpress", f"서재에서 {SUPPORTED_LABEL} 파일이 있는 책을 선택하세요.", show=True)
            return

        labels = [profile.label for profile in PROFILES.values()]
        label, accepted = QInputDialog.getItem(
            self.gui, "Bookpress", f"파일 {len(books)}개의 압축 방식",
            labels, tuple(PROFILES).index(DEFAULT_MODE), False,
        )
        if not accepted:
            return
        minimum_savings, accepted = QInputDialog.getInt(
            self.gui, "Bookpress · 최소 절감률", "서재 교체 시 이 비율(%)을 초과해 줄어든 파일만 교체합니다.",
            DEFAULT_MINIMUM_SAVINGS, 0, 100,
        )
        if not accepted:
            return
        destination, accepted = QInputDialog.getItem(
            self.gui, "Bookpress · 저장 방법", "압축 결과를 어디에 저장할까요?",
            [SAVE_TO_FOLDER, REPLACE_IN_LIBRARY, REPLACE_WITH_FOLDER_BACKUP], 2, False,
        )
        if not accepted:
            return

        folder = None
        backup_folder = None
        refresh_ids = ()
        if destination == SAVE_TO_FOLDER:
            selected_folder = QFileDialog.getExistingDirectory(self.gui, "압축 사본 저장 폴더")
            if not selected_folder:
                return
            folder = Path(selected_folder)
        elif destination in (REPLACE_IN_LIBRARY, REPLACE_WITH_FOLDER_BACKUP):
            if destination == REPLACE_WITH_FOLDER_BACKUP:
                selected_folder = QFileDialog.getExistingDirectory(self.gui, "원본 백업을 저장할 폴더")
                if not selected_folder:
                    return
                backup_folder = Path(selected_folder)
            refresh_ids = tuple(dict.fromkeys(book_id for book_id, _, _ in books))
        else:
            return

        mode = tuple(PROFILES)[labels.index(label)]
        job = ThreadedJob(
            "bookpress", f"Bookpress · 파일 {len(books)}개 압축", export_books,
            (db, books, folder, mode, self.plugin_path),
            {"backup_folder": backup_folder, "minimum_savings": minimum_savings},
            Dispatcher(partial(self.compression_finished, db=db, refresh_ids=refresh_ids)),
            killable=False,
        )
        self.gui.job_manager.run_threaded_job(job)

    def compression_finished(self, job, *, db, refresh_ids):
        if refresh_ids and self.gui.current_db.new_api is db:
            view = self.gui.library_view
            model = view.model()
            model.refresh_ids(refresh_ids)
            current = view.currentIndex()
            if current.isValid():
                model.current_changed(current, QModelIndex())
        if job.failed:
            error_dialog(self.gui, "Bookpress", "압축 작업을 완료하지 못했습니다.",
                         det_msg=job.details, show=True)
            return
        saved, unchanged, failed, savings, details = job.result
        operation = "교체" if refresh_ids else "저장"
        info_dialog(self.gui, "Bookpress", f"{saved}개 {operation} · {unchanged}개 원본 유지 · {failed}개 오류\n"
                    f"{savings:,} B 절감", det_msg="\n".join(details), show=True)
