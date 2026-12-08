"""The one commit-step glue shared by the migration window, the Commit Changes window and the Part Deleted window.

A CommitPanel owns layout and state and never starts git; this host runs its jobs: a probe that a newer probe
supersedes (generations, so an old answer never reaches the screen), Check again, switch to main, the commit
itself and the amber-file diff views. It moved out of the migration window (Phase 22, plan 04), which now passes
its own dialog surface through the `log`, `run_content`, `open_check` and `notify` hooks.

Every git call runs on a worker made by `spawn`; the host never touches the GUI from a worker, and a window that
closes calls shutdown() so no QThread is destroyed while it runs.
"""

import threading
from collections.abc import Callable

from ..gittexts import STEP_CRASHED, SWITCH_FAILED
from ..importer.commit_plan import CommitPlan
from ..importer.commit_step import CommitOutcome, CommitProbe, SwitchOutcome, combined_view
from ..importer.content import ContentText
from ..models import Issue, Severity
from .commit_panel import CommitPanel
from .import_dialog import TaskWorker
from .notify import level_for

VIEW_FAILED = "The view of the file could not be built: {reason}. Close it and try again."


def failed_view(reason: str) -> tuple[Issue, ContentText]:
    """What a double click on a file shows and logs when its view could not be built: the same sentence in both."""
    sentence = VIEW_FAILED.format(reason=reason)
    issue = Issue(Severity.ERROR, "commit.view_failed", sentence)
    return issue, ContentText(title="Changes in the file", header="", body=sentence, kind="error")


class CommitStepHost:
    """Drives one CommitPanel: probe, Check again, switch to main, commit and the file views.

    core needs probe_commit, run_commit, switch_to_main and (for the file views) changed_diff and pre_import_diff,
    and recheck_commit unless `recheck` is given. spawn(fn) returns a TaskWorker for fn(progress).

    log(issues) receives every Issue list the steps produce. run_content(build) shows a ContentText built off the GUI
    thread. open_check(rel_path, name) opens Check Atomic Parts on the first failing part. notify(title, lines, level)
    shows the one dialog of a failed step; None means the window's own area (the panel's strip and outcome) is the one
    surface and no dialog opens (UI-SPEC section 10).

    probe_applied(probe) runs after every probe the panel took, commit_done(outcome) after every commit outcome the
    panel showed, switch_done() after every Switch to main, well or not. recheck() replaces Check again: a window that
    re-reads its own plan calls replace_plan itself. confirm(plan, message) is the last question before a commit starts:
    a window whose ticks make the plan answers False when the plan is not what it shows, and nothing is committed.
    """

    def __init__(
        self,
        panel: CommitPanel,
        core,
        kicad_fp_dir,
        spawn: Callable[..., TaskWorker],
        *,
        log: Callable[[list], None],
        run_content: Callable[[Callable], None],
        open_check: Callable[[str, str], None],
        notify: Callable[[str, list, str], None] | None = None,
        probe_applied: Callable[[CommitProbe], None] | None = None,
        commit_done: Callable[[object], None] | None = None,
        recheck: Callable[[], None] | None = None,
        switch_done: Callable[[], None] | None = None,
        confirm: Callable[[CommitPlan, str], bool] | None = None,
    ):
        self._panel = panel
        self._core = core
        self._kicad_fp_dir = kicad_fp_dir
        self._spawn = spawn
        self._log = log
        self._run_content = run_content
        self._open_check = open_check
        self._notify = notify
        self._probe_applied = probe_applied
        self._commit_done = commit_done
        self._recheck = recheck
        self._switch_done = switch_done
        self._confirm = confirm
        self._plan: CommitPlan | None = None
        self._probe: CommitProbe | None = None
        self._probe_worker: TaskWorker | None = None
        self._git_worker: TaskWorker | None = None
        self._probe_cancels: list[threading.Event] = []
        self._closing = False

        panel.commit_requested.connect(self._on_commit_requested)
        panel.switch_requested.connect(self._on_switch_requested)
        panel.file_activated.connect(self._on_file_activated)
        panel.check_again_requested.connect(self._on_check_again)
        panel.open_check_requested.connect(self._on_open_check_requested)

    # -- state -----------------------------------------------------------------------------------

    def is_committing(self) -> bool:
        return self._git_worker is not None

    @property
    def plan(self) -> CommitPlan | None:
        return self._plan

    @property
    def probe(self) -> CommitProbe | None:
        """The probe the panel shows, or None while a newer one runs."""
        return self._probe

    def start(self, plan: CommitPlan):
        """Show a plan (the message is set from it) and probe it."""
        self._plan = plan
        self._panel.show_plan(plan)
        self._start_probe()

    def replace_plan(self, plan: CommitPlan | None, *, keep_outcome: bool = False) -> bool:
        """Judge another plan: the message and the parent choice stay, the older probe is dropped, a new one starts.

        None means nothing is left to commit: no probe runs and the panel shows no refusal. Returns False (and
        changes nothing) while a commit or a switch runs, because the files are in use then.
        """
        if not self.begin_plan(plan, keep_outcome=keep_outcome):
            return False
        if plan is not None:
            self._launch_probe()
        return True

    def begin_plan(self, plan: CommitPlan | None, *, keep_outcome: bool = False) -> bool:
        """Show another plan as "checking" and drop every older probe, but start no probe yet.

        A window whose ticks change quickly calls launch_probe() once they stop; until then Commit stays off.
        Same rules and return value as replace_plan.
        """
        if self._closing or self._git_worker is not None:
            return False
        self._plan = plan
        for older in self._probe_cancels:
            older.set()
        self._probe_cancels = []
        self._probe = None
        self._probe_worker = None
        if plan is None:
            self._panel.show_idle(keep_outcome=keep_outcome)
            return True
        self._panel.begin_reprobe(plan, keep_outcome=keep_outcome)
        return True

    def launch_probe(self):
        """Probe the plan begin_plan showed (nothing happens while a commit runs, or when there is no plan)."""
        if self._closing or self._git_worker is not None or self._plan is None:
            return
        self._launch_probe()

    def shutdown(self):
        """Stop any running probe/check (never a commit itself) when the window is torn down."""
        self._closing = True
        for event in self._probe_cancels:
            event.set()

    # -- probe -----------------------------------------------------------------------------------

    def _begin_probe_generation(self) -> threading.Event:
        for older in self._probe_cancels:
            older.set()
        event = threading.Event()
        self._probe_cancels = [event]
        self._probe = None
        return event

    def _start_probe(self, *, reprobe: bool = False):
        if self._closing or self._plan is None:
            return
        if reprobe:
            self._panel.begin_reprobe()
        self._launch_probe()

    def _launch_probe(self):
        if self._closing or self._plan is None:
            return
        event = self._begin_probe_generation()
        core, fp_dir, plan = self._core, self._kicad_fp_dir, self._plan

        def task(progress):
            return core.probe_commit(plan, kicad_fp_dir=fp_dir, cancelled=event.is_set)

        worker = self._spawn(task)
        self._probe_worker = worker
        worker.result.connect(lambda probe, w=worker: self._on_probe_done(w, probe))
        worker.failed.connect(lambda text, w=worker: self._on_probe_failed(w, text))
        worker.start()

    def _on_probe_done(self, worker: TaskWorker, probe: CommitProbe):
        if worker is not self._probe_worker:
            return
        self._probe_worker = None
        if self._closing:
            return
        self._probe = probe
        self._panel.apply_probe(probe)
        if probe.issues:
            self._log(list(probe.issues))
        if self._probe_applied is not None:
            self._probe_applied(probe)

    @staticmethod
    def _crash_issue(text: str) -> Issue:
        return Issue(Severity.ERROR, "commit.step_crashed", STEP_CRASHED.format(reason=text))

    def _on_probe_failed(self, worker: TaskWorker, text: str):
        """A probe or a re-read that stopped with an error is shown like any other unavailable state, and logged."""
        issue = self._crash_issue(text)
        self._on_probe_done(worker, CommitProbe(state="unavailable", reason=issue.text, issues=(issue,)))

    def _on_check_again(self):
        if self._git_worker is not None or self._probe_worker is not None or self._closing or self._plan is None:
            return
        if self._recheck is not None:
            self._recheck()
            return
        event = self._begin_probe_generation()
        self._panel.begin_reprobe()
        core, fp_dir, plan = self._core, self._kicad_fp_dir, self._plan

        def task(progress):
            return core.recheck_commit(plan, kicad_fp_dir=fp_dir, cancelled=event.is_set)

        worker = self._spawn(task)
        self._probe_worker = worker
        worker.result.connect(lambda result, w=worker: self._on_recheck_done(w, result))
        worker.failed.connect(lambda text, w=worker: self._on_probe_failed(w, text))
        worker.start()

    def _on_recheck_done(self, worker: TaskWorker, result):
        if worker is not self._probe_worker:
            return
        self._probe_worker = None
        if self._closing:
            return
        new_plan, probe = result
        self._plan = new_plan
        self._panel.begin_reprobe(new_plan)
        self._probe = probe
        self._panel.apply_probe(probe)
        if probe.issues:
            self._log(list(probe.issues))
        if self._probe_applied is not None:
            self._probe_applied(probe)

    # -- switch and commit -------------------------------------------------------------------------

    def _on_switch_requested(self):
        if self._git_worker is not None or self._probe_worker is not None or self._closing or self._plan is None:
            return
        core, plan = self._core, self._plan
        self._panel.set_switching()
        worker = self._spawn(lambda progress: core.switch_to_main(plan))
        self._git_worker = worker
        worker.result.connect(lambda outcome, w=worker: self._on_switch_done(w, outcome))
        worker.failed.connect(lambda text, w=worker: self._on_switch_done(w, SwitchOutcome(False, (self._crash_issue(text),))))
        worker.start()

    def _on_switch_done(self, worker: TaskWorker, outcome):
        if self._git_worker is worker:
            self._git_worker = None
        if self._closing:
            return
        self._log(list(outcome.issues))
        if outcome.ok:
            self._start_probe(reprobe=True)
        else:
            self._show_switch_failed(outcome)
        if self._switch_done is not None:
            self._switch_done()

    def _show_switch_failed(self, outcome):
        texts = [i.text for i in outcome.issues if i.severity is Severity.ERROR] or [i.text for i in outcome.issues]
        shown = texts[0] if texts else SWITCH_FAILED
        self._panel.show_switch_failed(shown)
        if self._notify is not None:
            self._notify("Commit", [shown], "error")

    def _on_commit_requested(self, message: str, bump_parent: bool):
        if self._git_worker is not None or self._probe_worker is not None or self._closing or self._plan is None:
            return
        probe = self._probe
        if probe is None:
            return
        if self._confirm is not None and not self._confirm(self._plan, message):
            return
        core, fp_dir, plan = self._core, self._kicad_fp_dir, self._plan
        self._panel.set_committing()
        worker = self._spawn(
            lambda progress, br=probe.branch: core.run_commit(
                plan, message, bump_parent, expected_branch=br, progress=progress, kicad_fp_dir=fp_dir,
            )
        )
        self._git_worker = worker
        worker.progress.connect(self._on_commit_progress)
        worker.result.connect(lambda outcome, w=worker: self._on_commit_done(w, outcome))
        worker.failed.connect(lambda text, w=worker: self._on_commit_done(w, CommitOutcome(issues=(self._crash_issue(text),))))
        worker.start()

    def _on_commit_progress(self, message: str, current: int, total: int):
        if self.is_committing():
            self._panel.set_step(message)

    def _on_commit_done(self, worker: TaskWorker, outcome):
        if self._git_worker is worker:
            self._git_worker = None
        if self._closing:
            return
        self._panel.show_outcome(outcome)
        if outcome.issues:
            self._log(list(outcome.issues))
        if not self._panel.committed():
            self._start_probe(reprobe=True)
            problems = [i for i in outcome.issues if i.severity in (Severity.ERROR, Severity.WARNING)]
            if problems and self._notify is not None:
                self._notify("Commit", [i.text for i in problems], level_for(problems))
        if self._commit_done is not None:
            self._commit_done(outcome)

    # -- the file views ------------------------------------------------------------------------------

    def _on_file_activated(self, rel: str):
        cplan, probe = self._plan, self._probe
        if cplan is None or self._closing:
            return
        core = self._core
        cfile = next((f for f in cplan.files if f.rel == rel), None)
        stale = probe.stale if probe is not None else ()
        marked = cfile is not None and bool(cfile.note or cfile.display in stale)
        dirty = probe is not None and rel in probe.dirty_before
        if marked and dirty:
            self._run_content(
                lambda cp=cplan, r=rel: combined_view(core.changed_diff(cp, r), core.pre_import_diff(cp, r))
            )
        elif marked:
            self._run_content(lambda cp=cplan, r=rel: core.changed_diff(cp, r))
        else:
            self._run_content(lambda cp=cplan, r=rel: core.pre_import_diff(cp, r))

    def _on_open_check_requested(self, rel_path: str, name: str):
        self._open_check(rel_path, name)
