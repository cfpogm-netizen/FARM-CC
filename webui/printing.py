"""Aperçu avant impression (QtWebEngine / interface web).

Extrait de l'ancien ``widgets.py`` (interface PyQt5 classique) pour que
l'impression des rapports ne dépende plus de QFluentWidgets.
"""
from __future__ import annotations

from PyQt6.QtCore import QSizeF
from PyQt6.QtGui import (
    QPageLayout, QPageSize, QTextCursor, QTextDocument, QTextDocumentFragment, QTextFormat, QTextTable,
)
from PyQt6.QtPrintSupport import QPrintPreviewDialog, QPrinter


def _make_printer(landscape: bool) -> QPrinter:
    pr = QPrinter(QPrinter.PrinterMode.HighResolution)
    pr.setPageSize(QPageSize(QPageSize.PageSizeId.A4))
    pr.setPageOrientation(
        QPageLayout.Orientation.Landscape if landscape else QPageLayout.Orientation.Portrait)
    return pr


def _table_row_layout(table: QTextTable, row: int, layout):
    seen_cells = set()
    first_blocks = []
    row_top = float("inf")
    row_bottom = float("-inf")
    cell_padding = table.format().cellPadding() + table.format().border()
    for column in range(table.columns()):
        cell = table.cellAt(row, column)
        cell_id = (cell.row(), cell.column())
        if cell.row() != row or cell_id in seen_cells:
            continue
        seen_cells.add(cell_id)
        cursor = cell.firstCursorPosition()
        first_blocks.append(cursor.block())
        last_position = cell.lastCursorPosition().position()
        block = cursor.block()
        while block.isValid() and block.position() <= last_position:
            rect = layout.blockBoundingRect(block)
            row_top = min(row_top, rect.top())
            row_bottom = max(row_bottom, rect.bottom())
            block = block.next()
    if not first_blocks:
        return [], 0.0, 0.0
    return first_blocks, row_top, row_bottom + cell_padding


def _set_page_break_before(block) -> None:
    block_format = block.blockFormat()
    block_format.setPageBreakPolicy(
        block_format.pageBreakPolicy() | QTextFormat.PageBreakFlag.PageBreak_AlwaysBefore
    )
    QTextCursor(block).setBlockFormat(block_format)


def _split_table_before_row(table: QTextTable, row: int) -> bool:
    split_row = row
    while True:
        adjusted_row = split_row
        for source_row in range(split_row):
            for column in range(table.columns()):
                cell = table.cellAt(source_row, column)
                if cell.row() != source_row or cell.column() != column:
                    continue
                if source_row + cell.rowSpan() > split_row:
                    adjusted_row = min(adjusted_row, source_row)
        if adjusted_row == split_row:
            break
        split_row = adjusted_row
    if split_row <= 0:
        return False

    source_cells = []
    for source_row in range(split_row, table.rows()):
        for column in range(table.columns()):
            cell = table.cellAt(source_row, column)
            if cell.row() != source_row or cell.column() != column:
                continue
            selection = cell.firstCursorPosition()
            selection.setPosition(cell.lastCursorPosition().position(), QTextCursor.MoveMode.KeepAnchor)
            source_cells.append((
                source_row - split_row,
                column,
                cell.rowSpan(),
                cell.columnSpan(),
                cell.format(),
                QTextDocumentFragment(selection),
            ))

    cursor = QTextCursor(table.document())
    cursor.beginEditBlock()
    try:
        cursor.setPosition(table.lastPosition() + 1)
        remaining_rows = table.rows() - split_row
        new_table = cursor.insertTable(remaining_rows, table.columns(), table.format())
        for local_row, column, row_span, column_span, _, _ in source_cells:
            if row_span > 1 or column_span > 1:
                new_table.mergeCells(local_row, column, row_span, column_span)
        for local_row, column, _, _, cell_format, fragment in source_cells:
            destination = new_table.cellAt(local_row, column)
            destination.setFormat(cell_format)
            destination.firstCursorPosition().insertFragment(fragment)

        table_format = new_table.format()
        table_format.setPageBreakPolicy(
            table_format.pageBreakPolicy() | QTextFormat.PageBreakFlag.PageBreak_AlwaysBefore
        )
        new_table.setFormat(table_format)
        table.removeRows(split_row, remaining_rows)
    finally:
        cursor.endEditBlock()
    return True


def _paginate_table_rows(doc: QTextDocument) -> None:
    page_height = doc.pageSize().height()
    if page_height <= 0:
        return

    max_iterations = sum(
        frame.rows() + 1
        for frame in doc.rootFrame().childFrames()
        if isinstance(frame, QTextTable)
    )
    for _ in range(max_iterations):
        layout = doc.documentLayout()
        changed = False
        tables = [
            frame for frame in doc.rootFrame().childFrames()
            if isinstance(frame, QTextTable)
        ]
        split_rows = {}
        for table in tables:
            cursor = QTextCursor(doc)
            cursor.setPosition(max(0, table.firstPosition() - 1))
            previous_block = cursor.block()
            title_block = previous_block if previous_block.blockFormat().headingLevel() > 0 else None
            for row in range(table.rows()):
                blocks, row_top, row_bottom = _table_row_layout(table, row, layout)
                if not blocks or row_bottom - row_top > page_height:
                    continue
                row_page_bottom = (row_top - row_top % page_height) + page_height
                row_page = int(row_top // page_height)
                if row == 0 and title_block is not None:
                    title_top = layout.blockBoundingRect(title_block).top()
                    title_page_bottom = (title_top - title_top % page_height) + page_height
                    title_page = int(title_top // page_height)
                    title_row_split = (
                        title_page != row_page or row_bottom > title_page_bottom + 0.5
                    )
                    if (
                        title_row_split
                        and row_bottom - title_top <= page_height
                        and not title_block.blockFormat().pageBreakPolicy()
                        & QTextFormat.PageBreakFlag.PageBreak_AlwaysBefore
                    ):
                        _set_page_break_before(title_block)
                        changed = True
                        break
                if row_bottom <= row_page_bottom + 0.5:
                    continue
                if row == 0:
                    if title_block is not None:
                        if title_block.blockFormat().pageBreakPolicy() & QTextFormat.PageBreakFlag.PageBreak_AlwaysBefore:
                            continue
                        _set_page_break_before(title_block)
                    else:
                        table_format = table.format()
                        if table_format.pageBreakPolicy() & QTextFormat.PageBreakFlag.PageBreak_AlwaysBefore:
                            continue
                        table_format.setPageBreakPolicy(
                            table_format.pageBreakPolicy() | QTextFormat.PageBreakFlag.PageBreak_AlwaysBefore
                        )
                        table.setFormat(table_format)
                    changed = True
                    break
                split_rows.setdefault(table, []).append(row)
            if changed:
                break
        if not changed and split_rows:
            for table, rows in split_rows.items():
                for row in sorted(set(rows), reverse=True):
                    _split_table_before_row(table, row)
            changed = True
        if not changed:
            break


def _print_document(html_text: str, printer: QPrinter) -> QTextDocument:
    doc = QTextDocument()
    doc.setHtml(html_text)
    doc.setPageSize(QSizeF(printer.pageRect(QPrinter.Unit.Point).size()))
    _paginate_table_rows(doc)
    return doc


def print_html(parent, html_text: str, landscape: bool = False):
    """Aperçu avant impression (imprimante réelle ou « Enregistrer en PDF »)."""
    printer = _make_printer(landscape)
    dlg = QPrintPreviewDialog(printer, parent)
    dlg.resize(1000, 760)

    def paint(printer):
        _print_document(html_text, printer).print(printer)

    dlg.paintRequested.connect(paint)
    dlg.exec()