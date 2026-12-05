"""kioku.windows: desktop dialogs fitted to a phone's width. Long check box
texts wrap, side-by-side rows and label/field grids stack, a fixed-height box
grows with its wrapped text (Preferences on an iPhone: GitHub issue reports
of pages wider than the screen and AnkiHub's text cut off). Dialogs taller
than the screen scroll (the RWKV fork's research invitation)."""

from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import QRect
from PyQt6.QtWidgets import (
    QApplication,
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from kioku import windows

app = QApplication.instance() or QApplication([])
SCREEN = QRect(0, 0, 400, 800)
LONG = "Show fuzz delta next to answer button intervals, and a little more text"


def fit(dialog: QDialog) -> None:
    windows._screen_available = lambda: QRect(SCREEN)
    dialog.show()
    app.processEvents()
    windows._fit_children(dialog, SCREEN)
    dialog.resize(SCREEN.size())
    for _ in range(5):
        app.processEvents()


def test_long_check_box_text_wraps_and_still_toggles() -> None:
    dialog = QDialog()
    box = QCheckBox(LONG * 2)
    QVBoxLayout(dialog).addWidget(box)
    fit(dialog)
    label = dialog.findChild(windows._ButtonText)
    assert label is not None and label.wordWrap() and label.text() == LONG * 2
    assert box.text() == ""
    assert dialog.layout().totalMinimumSize().width() <= SCREEN.width()
    label.mouseReleaseEvent(type("E", (), {"position": lambda self: label.rect().center().toPointF()})())
    assert box.isChecked()
    # Anki hides and disables check boxes after building the dialog
    box.setEnabled(False)
    assert not label.isEnabled()
    box.hide()
    assert label.parentWidget().isHidden()
    box.show()
    assert not label.parentWidget().isHidden()
    # fitting again (the phone turned) doesn't wrap twice
    windows._fit_children(dialog, SCREEN)
    assert len(dialog.findChildren(windows._ButtonText)) == 1


def test_group_boxes_side_by_side_stack() -> None:
    dialog = QDialog()
    row = QHBoxLayout()
    for title in ("Review", "Answer keys"):
        group = QGroupBox(title)
        QVBoxLayout(group).addWidget(QLabel(title))
        row.addWidget(group)
    QVBoxLayout(dialog).addLayout(row)
    fit(dialog)
    assert row.direction() == row.Direction.TopToBottom


def test_label_field_grid_stacks_when_too_wide() -> None:
    dialog = QDialog()
    grid = QGridLayout()
    label = QLabel("Next day starts at, a long label")
    spin = QSpinBox()
    spin.setSuffix(" hours past midnight, and then some")
    grid.addWidget(label, 0, 0)
    grid.addWidget(spin, 0, 1)
    QVBoxLayout(dialog).addLayout(grid)
    fit(dialog)
    assert grid.getItemPosition(grid.indexOf(label))[:2] == (0, 0)
    assert grid.getItemPosition(grid.indexOf(spin))[:2] == (1, 0)
    # the spin box isn't squeezed below its text
    assert spin.width() >= spin.sizeHint().width() or spin.width() >= SCREEN.width() - 64


def test_narrow_rows_stay_side_by_side() -> None:
    dialog = QDialog()
    row = QHBoxLayout()
    row.addWidget(QLabel("Name"))
    row.addWidget(QPushButton("Log In"))
    QVBoxLayout(dialog).addLayout(row)
    fit(dialog)
    assert row.direction() == row.Direction.LeftToRight


def test_fixed_height_box_grows_with_wrapped_text() -> None:
    dialog = QDialog()
    group = QGroupBox("AnkiHub")
    group.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
    text = QLabel("AnkiHub provides collaborative deck editing and additional study tools. " * 3)
    text.setWordWrap(True)
    row = QHBoxLayout(group)
    row.addWidget(text)
    row.addWidget(QPushButton("Log In"))
    layout = QVBoxLayout(dialog)
    layout.addWidget(group)
    layout.addStretch()
    fit(dialog)
    assert text.height() >= text.heightForWidth(text.width())


def test_main_window_rows_are_left_alone() -> None:
    # only dialogs: the browser's search row has its own handling
    window = QWidget()
    row = QHBoxLayout(window)
    for title in ("A", "B"):
        row.addWidget(QGroupBox(title))
    fit_window = windows._fit_children
    fit_window(window, SCREEN)
    assert row.direction() == row.Direction.LeftToRight


def tall_dialog() -> tuple[QDialog, QDialogButtonBox, list[QLabel]]:
    """Like the RWKV fork's research invitation: long explanations, then a
    button box."""
    dialog = QDialog()
    layout = QVBoxLayout(dialog)
    labels = []
    for _ in range(12):
        label = QLabel(LONG * 8)
        label.setWordWrap(True)
        layout.addWidget(label)
        labels.append(label)
    buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
    layout.addWidget(buttons)
    return dialog, buttons, labels


def test_tall_dialog_scrolls_with_its_buttons_below() -> None:
    dialog, buttons, labels = tall_dialog()
    fit(dialog)
    windows._scroll_dialog(dialog)
    for _ in range(5):
        app.processEvents()
    scroll = dialog.findChild(QScrollArea, windows.SCROLL_BODY)
    assert scroll is not None
    assert scroll.widget().height() > scroll.viewport().height()
    # no row squeezed onto the next
    for label in labels:
        assert label.height() >= label.heightForWidth(label.width())
        assert scroll.isAncestorOf(label)
    # the buttons stay in reach below the scrolling part
    assert not scroll.isAncestorOf(buttons) and buttons.isVisible()
    assert buttons.geometry().top() >= scroll.geometry().bottom()
    # once only
    windows._scroll_dialog(dialog)
    assert len(dialog.findChildren(QScrollArea, windows.SCROLL_BODY)) == 1


def test_dialog_with_a_list_does_not_scroll_as_a_whole() -> None:
    dialog, _buttons, _labels = tall_dialog()
    dialog.layout().insertWidget(0, QListWidget())
    fit(dialog)
    windows._scroll_dialog(dialog)
    assert dialog.findChild(QScrollArea, windows.SCROLL_BODY) is None


def test_short_wrapped_label_can_get_narrower_than_its_line() -> None:
    # Qt's minimum width for a wrapped label with a short text is its one
    # line: the research dialog's "Your campaign ID: <uuid>"
    dialog = QDialog()
    label = QLabel("Your campaign ID: 6dd22fd0-1234-4abc-8def-0123456789ab and more")
    label.setWordWrap(True)
    row = QVBoxLayout()
    row.setContentsMargins(120, 0, 0, 0)
    row.addWidget(label)
    QVBoxLayout(dialog).addLayout(row)
    fit(dialog)
    assert dialog.layout().totalMinimumSize().width() <= SCREEN.width()
    assert label.height() >= label.heightForWidth(label.width())


def test_window_that_shrinks_itself_fills_the_screen_again() -> None:
    # the research dialog calls adjustSize() when its details open
    dialog = QDialog()
    QVBoxLayout(dialog).addWidget(QLabel("text"))
    fit(dialog)
    dialog.adjustSize()
    manager = type("M", (), {"_border": staticmethod(lambda w: None), "_manageable": lambda self, w: True})()
    windows.WindowManager._refill(manager, dialog)
    assert dialog.geometry() == SCREEN
