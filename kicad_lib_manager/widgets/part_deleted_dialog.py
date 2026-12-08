"""The Part Deleted window (Phase 22, plan 18; D-16, UI-SPEC section 8): the result of Delete Part and its Commit step.

It is the Import Result view's layout (ImportResultView.show_deleted): the banner, Files deleted and Files kept on the
left, the import's Commit step on the right with the message `Remove {part} from {library}`, Commit and Close in the
bottom bar. Nothing is committed before a click on Commit; skipping it leaves the deletion in Custom and the Commit
Changes (n) button shows it. A Custom that is not a Git repository, or no Git, only makes the Commit step say so.

The window is window-modal over the main window. Every Git call runs on a worker made by `_spawn`; the window cannot
close while a commit or a switch to main runs, and a close during a read waits for it (nothing is destroyed running).
"""

from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QSize, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import QDialog, QStyle, QVBoxLayout

from ..importer.commit_step import changed_diff, pre_import_diff, probe_commit, recheck_commit, run_commit, switch_to_main
from ..importer.content import ContentText
from ..importer.delete_part import NOT_COMMITTED_LOG, DeleteResult, delete_commit_plan
from ..models import Issue, Severity
from . import notify, theme
from .commit_host import CommitStepHost, failed_view
from .commit_panel import CommitPanel
from .content_view import ContentViewDialog
from .git_identity_dialog import GitIdentityDialog, IdentityCore, open_identity_window
from .import_dialog import TaskWorker, screen_area
from .import_result import ImportResultView
from .object_names import named_widgets

WINDOW_TITLE = "Part Deleted - KiCad Library Manager"
HELP_TEXT = "Help"
HELP_TOPIC = "library_tree#deleting-a-part"  # the User Guide's key of the section Deleting a part (Library Tree page)
_HELP_TIP = "Open the User Guide on Deleting a part (F1). This window stays open."
_WINDOW_SIZE = QSize(940, 480)
_MIN_SIZE = QSize(720, 360)
_FRAME_ALLOWANCE = QSize(16, 40)


@dataclass(frozen=True)
class DeleteCore:
    """The functions the Part Deleted window calls; tests replace single fields with fakes (no git in a window test)."""

    commit_plan: object = delete_commit_plan
    probe_commit: object = probe_commit
    recheck_commit: object = recheck_commit
    run_commit: object = run_commit
    switch_to_main: object = switch_to_main
    pre_import_diff: object = pre_import_diff
    changed_diff: object = changed_diff


@named_widgets(
    "partDeletedDialog",
    {
        "_view": "resultView", "_commit_panel": "commitPanel"
    },
)
class PartDeletedDialog(QDialog):
    """The result of a delete that was done, with the Commit step. Emits issues_logged(list[Issue])."""

    issues_logged = Signal(list)
    atomic_check_requested = Signal(str, str)

    def __init__(
        self,
        result: DeleteResult,
        kicad_fp_dir: Path | None,
        *,
        core: DeleteCore | None = None,
        identity_core: IdentityCore | None = None,
        show_guide=None,
        checkout_text: str | None = None,
        parent=None,
    ):
        super().__init__(parent)
        self._result = result
        self._kicad_fp_dir = kicad_fp_dir
        self._core = core or DeleteCore()
        self._identity_core = identity_core
        self._show_guide = show_guide
        self._identity_dialog: GitIdentityDialog | None = None
        self._workers: list[TaskWorker] = []
        self._content_views: list[ContentViewDialog] = []
        self._closing = False
        self._not_committed_logged = False  # the closing line is logged once per window
        self._pending_result: int | None = None
        self._commit_panel: CommitPanel | None = None
        self._commit_host: CommitStepHost | None = None
        self._fit_sizes: list[QSize] = []
        self._user_sized = False

        self.setWindowTitle(WINDOW_TITLE)
        self.setWindowModality(Qt.WindowModality.WindowModal)
        self.setMinimumSize(_MIN_SIZE)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(theme.SP_MD, theme.SP_MD, theme.SP_MD, theme.SP_MD)
        outer.setSpacing(theme.SP_SM)

        self._help_action = QAction(HELP_TEXT, self)
        self._help_action.setIcon(self.style().standardIcon(QStyle.StandardPixmap.SP_DialogHelpButton))
        self._help_action.setToolTip(_HELP_TIP)
        self._help_action.setShortcut(QKeySequence("F1"))
        self._help_action.setShortcutContext(Qt.ShortcutContext.WindowShortcut)
        self._help_action.triggered.connect(self._on_help)

        view = ImportResultView()
        self._view = view
        view.set_help_action(self._help_action)
        view.close_button.clicked.connect(self.accept)
        view.content_changed.connect(self._request_fit)
        outer.addWidget(view)
        view.show_deleted(result)
        if checkout_text:
            view.set_status("checkout_hint", checkout_text, Severity.WARNING)
        # Close is the default button (Enter closes the window and nothing else happens)
        view.close_button.setAutoDefault(True)
        view.close_button.setDefault(True)
        view.close_button.setFocus()

        self._fit_timer = QTimer(self)
        self._fit_timer.setSingleShot(True)
        self._fit_timer.setInterval(0)
        self._fit_timer.timeout.connect(self._fit_height)
        self.resize(_WINDOW_SIZE)
        self._start_commit_step()

    # -- status -----------------------------------------------------------------------------------------------

    def result_view(self) -> ImportResultView:
        return self._view

    def commit_panel(self) -> CommitPanel | None:
        return self._commit_panel

    def delete_result(self) -> DeleteResult:
        return self._result

    def is_committing(self) -> bool:
        """True while a commit or Switch to main runs: the window cannot close then."""
        return self._commit_host is not None and self._commit_host.is_committing()

    def is_busy(self) -> bool:
        return self.is_committing() or any(worker.isRunning() for worker in self._workers)

    # -- the commit step (D-16): nothing is committed before the user clicks Commit -------------------------------

    def _start_commit_step(self):
        self._clear_commit_host()
        cplan = self._core.commit_plan(self._result)
        panel = CommitPanel()
        self._commit_panel = panel
        self._view.set_commit_panel(panel)
        host = CommitStepHost(
            panel, self._core, self._kicad_fp_dir, self._spawn,
            log=lambda issues: self.issues_logged.emit(list(issues)),
            run_content=self._run_content,
            open_check=lambda rel_path, name: self.atomic_check_requested.emit(rel_path, name),
            notify=self._notify,
            commit_done=lambda _outcome: self._sync_close_button(),
            probe_applied=lambda _probe: self._sync_close_button(),
        )
        self._commit_host = host
        panel.offer_identity(True)  # a commit Git cannot sign offers Git Name and Email... beside Check again
        panel.identity_requested.connect(self._on_identity_requested)
        panel.commit_requested.connect(self._sync_close_button)  # after the host's own slot: it knows a commit runs
        panel.switch_requested.connect(self._sync_close_button)
        host.start(cplan)

    def _clear_commit_host(self):
        host, self._commit_host = self._commit_host, None
        if host is not None:
            host.shutdown()

    def _log_not_committed(self):
        """The window closes with the removal not committed: one warning in the log, no question asked (D-16, T-22-58).

        Nothing is said when the removal was committed, when Custom already holds every file as it is (nothing is left
        to commit) or when Git cannot commit at all (the Commit step already says so in the window).
        """
        panel = self._commit_panel
        if panel is None or self._not_committed_logged or panel.committed():
            return
        probe = self._commit_host.probe if self._commit_host is not None else None
        if probe is not None and (probe.all_identical or probe.state == "unavailable"):
            return
        self._not_committed_logged = True
        self.issues_logged.emit([Issue(Severity.WARNING, "commit.not_committed", NOT_COMMITTED_LOG)])

    def _sync_close_button(self, *_args):
        """Close waits while a commit or a switch runs (the window would not close then anyway)."""
        self._view.close_button.setEnabled(not self.is_committing())

    def _on_identity_requested(self):
        """Git Name and Email... of the no_identity strip: the window opens over this one; closing it checks again."""
        if self._closing or self.is_committing() or self._commit_panel is None:
            return
        if self._identity_dialog is not None:
            self._identity_dialog.raise_()
            self._identity_dialog.activateWindow()
            return
        self._identity_dialog = open_identity_window(
            Path(self._result.plan.layout.repo_root), self, core=self._identity_core, show_guide=self._show_guide,
            on_log=lambda issues: self.issues_logged.emit(list(issues)), on_closed=self._on_identity_closed,
        )

    def _on_identity_closed(self):
        self._identity_dialog = None
        panel = self._commit_panel
        if panel is not None and not self._closing:
            panel.check_again_requested.emit()

    def _notify(self, title: str, lines, level: str):
        """One dialog over this window for a refused or failed Commit; the strip and the log keep the line."""
        notify.show_outcome(self, title, lines, level)

    def _on_help(self):
        if not self._closing and self._show_guide is not None:
            self._show_guide(HELP_TOPIC)

    # -- workers and the content view ---------------------------------------------------------------------------

    def _spawn(self, fn, tag=None) -> TaskWorker:
        worker = TaskWorker(fn, parent=self, tag=tag)
        self._workers.append(worker)
        worker.finished.connect(lambda w=worker: self._reap(w))
        return worker

    def _reap(self, worker: TaskWorker):
        worker.wait(2000)
        if worker in self._workers:
            self._workers.remove(worker)
        if self._closing and not any(w.isRunning() for w in self._workers):
            self._closing = False
            pending = self._pending_result
            self._pending_result = None
            QDialog.done(self, pending if pending is not None else int(QDialog.DialogCode.Rejected))

    def _run_content(self, build):
        """Build a ContentText on a worker (a diff or hash never runs on the GUI thread), then show it."""
        worker = self._spawn(lambda progress: build())
        worker.result.connect(self._on_content_ready)
        worker.failed.connect(self._on_content_failed)
        worker.start()

    def _on_content_failed(self, text: str):
        if self._closing:
            return
        issue, content = failed_view(text)
        self.issues_logged.emit([issue])
        self._on_content_ready(content)

    def _on_content_ready(self, content: ContentText):
        if self._closing:
            return
        view = ContentViewDialog(content, parent=self)
        self._content_views.append(view)
        view.finished.connect(lambda _result=0, v=view: self._content_views.remove(v) if v in self._content_views else None)
        view.open()

    # -- the height: the window shrinks to what the result needs, never above the first size ----------------------

    def _request_fit(self):
        if not self._fit_timer.isActive():
            self._fit_timer.start()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if event.size() not in self._fit_sizes and event.oldSize().isValid() and self.isVisible():
            self._user_sized = True

    def showEvent(self, event):
        super().showEvent(event)
        self._request_fit()

    def _fit_height(self):
        if self._closing or self._user_sized or self.isMaximized():
            return
        view = self._view
        self.layout().activate()
        frame = (self.frameGeometry().size() - self.size()).expandedTo(_FRAME_ALLOWANCE)
        limit = screen_area(self).height() - frame.height()
        minimum = max(self.minimumSizeHint().height(), self.minimumHeight())
        needed = self.height() - view.height() + view.fitting_height()
        target = max(minimum, min(needed, limit))
        if target != self.height():
            self._fit_sizes.append(QSize(self.width(), target))
            self.resize(self.width(), target)

    # -- closing: never while a commit runs; a read in flight is waited for ----------------------------------------

    def done(self, r: int):
        if self.is_committing() or self._closing:
            return
        self._log_not_committed()
        self._fit_timer.stop()
        host = self._commit_host
        if host is not None:
            host.shutdown()
        if any(worker.isRunning() for worker in self._workers):
            self._closing = True
            self._pending_result = r
            return
        super().done(r)

    def closeEvent(self, event):
        if self.is_committing():
            event.ignore()
            return
        super().closeEvent(event)

