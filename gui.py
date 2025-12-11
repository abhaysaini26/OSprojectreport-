from __future__ import annotations
import math
import random
from typing import List

from PySide6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QTableWidget, QTableWidgetItem, QLineEdit, QSpinBox, QMessageBox,
    QTextEdit, QListWidget, QStackedWidget, QFrame, QComboBox, QFileDialog,
    QInputDialog
)
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QFont

from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.figure import Figure

from filesystem_core import VirtualDisk, RecoveryEngine, OptimizationEngine

ADMIN_PASSWORD = "admin123"


class MplCanvas(FigureCanvas):
    def __init__(self, title: str, ylabel: str, parent=None):
        self.fig = Figure(figsize=(4, 3), tight_layout=True)
        self.ax = self.fig.add_subplot(111)
        self.title = title
        self.ylabel = ylabel
        super().__init__(self.fig)
        self.setParent(parent)

    def update_plot(self, data: List[float]):
        self.ax.clear()
        if data:
            x = list(range(1, len(data) + 1))
            self.ax.plot(x, data, marker="o")
        self.ax.set_title(self.title)
        self.ax.set_xlabel("Operation")
        self.ax.set_ylabel(self.ylabel)
        self.ax.grid(True)
        self.draw()


class DiskGridWidget(QTableWidget):
    def __init__(self, disk: VirtualDisk, parent=None):
        super().__init__(parent)
        self.disk = disk
        self.setEditTriggers(QTableWidget.NoEditTriggers)
        self.setSelectionMode(QTableWidget.NoSelection)
        self.horizontalHeader().setVisible(False)
        self.verticalHeader().setVisible(False)
        self.refresh()

    def set_disk(self, disk: VirtualDisk):
        self.disk = disk
        self.refresh()

    def refresh(self):
        blocks = self.disk.blocks
        n = len(blocks)
        cols = max(10, int(math.sqrt(n)))
        rows = math.ceil(n / cols)

        self.setRowCount(rows)
        self.setColumnCount(cols)

        for r in range(rows):
            self.setRowHeight(r, 18)
        for c in range(cols):
            self.setColumnWidth(c, 18)

        for idx, blk in enumerate(blocks):
            r = idx // cols
            c = idx % cols
            item = QTableWidgetItem("")
            if blk.bad:
                item.setBackground(Qt.darkRed)
            elif blk.corrupted:
                item.setBackground(Qt.red)
            elif blk.used:
                item.setBackground(Qt.blue)
            else:
                item.setBackground(Qt.darkGreen)
            item.setToolTip(
                f"Block {blk.id}\n"
                f"Used: {blk.used}\n"
                f"Bad: {blk.bad}\n"
                f"Corrupted: {blk.corrupted}\n"
                f"File: {blk.file_name}"
            )
            self.setItem(r, c, item)


class DashboardPage(QWidget):
    def __init__(self, disk: VirtualDisk, parent=None):
        super().__init__(parent)
        self.disk = disk

        layout = QVBoxLayout(self)
        title = QLabel("System Dashboard & Analytics")
        title.setFont(QFont("Segoe UI", 18, QFont.Bold))
        title.setAlignment(Qt.AlignCenter)
        layout.addWidget(title)

        stats_layout = QHBoxLayout()
        self.lbl_used = QLabel()
        self.lbl_frag = QLabel()
        self.lbl_files = QLabel()
        self.lbl_avg_read = QLabel()
        self.lbl_crashes = QLabel()
        self.lbl_recovery = QLabel()
        self.lbl_risk = QLabel()

        for lbl in (self.lbl_used, self.lbl_frag, self.lbl_files,
                    self.lbl_avg_read, self.lbl_crashes, self.lbl_recovery, self.lbl_risk):
            lbl.setFont(QFont("Segoe UI", 10, QFont.Bold))
            stats_layout.addWidget(lbl)
        stats_layout.addStretch()
        layout.addLayout(stats_layout)

        graph_layout = QHBoxLayout()
        self.frag_canvas = MplCanvas("Fragmentation %", "Fragmentation %", self)
        self.usage_canvas = MplCanvas("Disk Usage %", "Usage %", self)
        layout.addLayout(graph_layout)
        graph_layout.addWidget(self.frag_canvas)
        graph_layout.addWidget(self.usage_canvas)

        self.read_canvas = MplCanvas("Average Read Time (ms)", "Read Time (ms)", self)
        layout.addWidget(self.read_canvas)

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh)
        self.timer.start(2000)

        self.refresh()

    def set_disk(self, disk: VirtualDisk):
        self.disk = disk
        self.refresh()

    def refresh(self):
        used = self.disk.used_ratio() * 100
        frag = self.disk.fragmentation_ratio() * 100
        files = len(self.disk.root.files)
        avg_read = (
            sum(self.disk.read_time_history) / len(self.disk.read_time_history)
            if self.disk.read_time_history else 0.0
        )

        self.lbl_used.setText(f"Used: {used:.1f}%")
        self.lbl_frag.setText(f"Fragmentation: {frag:.1f}%")
        self.lbl_files.setText(f"Files: {files}")
        self.lbl_avg_read.setText(f"Avg Read: {avg_read:.2f} ms")
        self.lbl_crashes.setText(f"Crashes: {self.disk.crash_count}")
        self.lbl_recovery.setText(f"Recoveries: {self.disk.recovery_success_count}")
        self.lbl_risk.setText(f"Failure Risk: {self.disk.predict_failure_risk()}")

        frag_data = [s["fragmentation"] * 100 for s in self.disk.stats_history]
        usage_data = [s["used_ratio"] * 100 for s in self.disk.stats_history]
        read_data = [s["avg_read_time"] for s in self.disk.stats_history]

        self.frag_canvas.update_plot(frag_data)
        self.usage_canvas.update_plot(usage_data)
        self.read_canvas.update_plot(read_data)


class FilesPage(QWidget):
    def __init__(self, disk: VirtualDisk, parent=None):
        super().__init__(parent)
        self.disk = disk

        layout = QVBoxLayout(self)
        title = QLabel("Files & Simple Directory")
        title.setFont(QFont("Segoe UI", 16, QFont.Bold))
        layout.addWidget(title)

        controls = QHBoxLayout()
        self.name_edit = QLineEdit()
        self.name_edit.setPlaceholderText("File name (e.g., img1.bin)")
        self.size_spin = QSpinBox()
        self.size_spin.setRange(1, 100)
        self.size_spin.setValue(5)
        self.size_spin.setPrefix("Blocks: ")

        self.type_combo = QComboBox()
        self.type_combo.addItems(["txt", "img", "bin", "media"])

        btn_create = QPushButton("Create File")
        btn_delete = QPushButton("Delete Selected")
        btn_read = QPushButton("Read Selected")

        controls.addWidget(self.name_edit)
        controls.addWidget(self.size_spin)
        controls.addWidget(self.type_combo)
        controls.addWidget(btn_create)
        controls.addWidget(btn_delete)
        controls.addWidget(btn_read)
        controls.addStretch()
        layout.addLayout(controls)

        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(
            ["Name", "Type", "Blocks", "Fragmented", "Reads", "Last Access"]
        )
        layout.addWidget(self.table)

        btn_create.clicked.connect(self.create_file)
        btn_delete.clicked.connect(self.delete_selected)
        btn_read.clicked.connect(self.read_selected)

        self.refresh()

    def set_disk(self, disk: VirtualDisk):
        self.disk = disk
        self.refresh()

    def refresh(self):
        files = list(self.disk.root.files.values())
        self.table.setRowCount(len(files))
        for row, f in enumerate(files):
            self.table.setItem(row, 0, QTableWidgetItem(f.name))
            self.table.setItem(row, 1, QTableWidgetItem(f.file_type))
            self.table.setItem(row, 2, QTableWidgetItem(str(f.size_blocks)))
            self.table.setItem(row, 3, QTableWidgetItem("Yes" if f.is_fragmented else "No"))
            self.table.setItem(row, 4, QTableWidgetItem(str(f.read_count)))
            self.table.setItem(row, 5, QTableWidgetItem(f.last_access.strftime("%H:%M:%S")))
        self.table.resizeColumnsToContents()

    def create_file(self):
        name = self.name_edit.text().strip()
        if not name:
            QMessageBox.warning(self, "Error", "Please enter file name.")
            return
        size = self.size_spin.value()
        ftype = self.type_combo.currentText()
        ok = self.disk.create_file(name, size, ftype)
        if not ok:
            QMessageBox.warning(self, "Error", "Could not create file. Check logs.")
        self.refresh()

    def _selected_file_name(self) -> str | None:
        row = self.table.currentRow()
        if row < 0:
            return None
        item = self.table.item(row, 0)
        return item.text() if item else None

    def delete_selected(self):
        name = self._selected_file_name()
        if not name:
            QMessageBox.information(self, "Info", "Select a file to delete.")
            return
        if self.disk.delete_file(name):
            self.refresh()

    def read_selected(self):
        name = self._selected_file_name()
        if not name:
            QMessageBox.information(self, "Info", "Select a file to read.")
            return
        t = self.disk.read_file(name)
        QMessageBox.information(self, "Read File", f"Read time: {t:.2f} ms")
        self.refresh()


class DiskViewPage(QWidget):
    def __init__(self, disk: VirtualDisk, parent=None):
        super().__init__(parent)
        self.disk = disk

        layout = QVBoxLayout(self)
        title = QLabel("Disk Block Visualization")
        title.setFont(QFont("Segoe UI", 16, QFont.Bold))
        layout.addWidget(title)

        self.grid = DiskGridWidget(self.disk)
        layout.addWidget(self.grid)

        legend = QLabel("Legend: 🟩 Free   🟦 Used   🟥 Corrupted   🟥 (dark) Bad Sector")
        layout.addWidget(legend)

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.grid.refresh)
        self.timer.start(2500)

    def set_disk(self, disk: VirtualDisk):
        self.disk = disk
        self.grid.set_disk(disk)


class CrashRecoveryPage(QWidget):
    def __init__(self, disk: VirtualDisk, recovery: RecoveryEngine, parent=None):
        super().__init__(parent)
        self.disk = disk
        self.recovery = recovery

        layout = QVBoxLayout(self)
        title = QLabel("Crash Simulation & Smart Recovery")
        title.setFont(QFont("Segoe UI", 16, QFont.Bold))
        layout.addWidget(title)

        controls = QHBoxLayout()
        self.severity_combo = QComboBox()
        self.severity_combo.addItems(["minor", "medium", "major", "catastrophic"])

        self.btn_snapshot = QPushButton("Take Snapshot")
        self.btn_crash = QPushButton("Simulate Crash")
        self.btn_fix = QPushButton("Fix Corrupted")
        self.btn_smart = QPushButton("Smart Recovery (Admin)")

        controls.addWidget(QLabel("Severity:"))
        controls.addWidget(self.severity_combo)
        controls.addWidget(self.btn_snapshot)
        controls.addWidget(self.btn_crash)
        controls.addWidget(self.btn_fix)
        controls.addWidget(self.btn_smart)
        controls.addStretch()
        layout.addLayout(controls)

        self.lbl_info = QLabel()
        layout.addWidget(self.lbl_info)

        self.btn_snapshot.clicked.connect(self.take_snapshot)
        self.btn_crash.clicked.connect(self.simulate_crash)
        self.btn_fix.clicked.connect(self.fix_corruption)
        self.btn_smart.clicked.connect(self.smart_recovery)

        self.update_info()

    def set_disk(self, disk: VirtualDisk, recovery: RecoveryEngine):
        self.disk = disk
        self.recovery = recovery
        self.update_info()

    def update_info(self):
        corr = len(self.disk.get_corrupted_block_ids())
        bad = len(self.disk.get_bad_block_ids())
        self.lbl_info.setText(
            f"Corrupted blocks: {corr} | Bad sectors: {bad} | Crashes: {self.disk.crash_count}"
        )

    def take_snapshot(self):
        self.recovery.take_snapshot()
        QMessageBox.information(self, "Snapshot", "Snapshot saved for recovery.")

    def simulate_crash(self):
        severity = self.severity_combo.currentText()
        r = self.disk.simulate_crash(severity)
        QMessageBox.warning(
            self, "Crash Simulated",
            f"{severity.title()} crash -> corrupted {r['corrupted']} blocks, bad {r['bad']} sectors."
        )
        self.update_info()

    def fix_corruption(self):
        fixed = self.disk.fix_corrupted_blocks()
        QMessageBox.information(self, "Fix Corruption", f"Fixed {fixed} blocks.")
        self.update_info()

    def smart_recovery(self):
        pwd, ok = QInputDialog.getText(self, "Admin Access", "Enter Admin Password:", QLineEdit.Password)
        if not ok or pwd != ADMIN_PASSWORD:
            QMessageBox.critical(self, "Access Denied", "Invalid Admin Password!")
            return

        report = self.recovery.smart_recovery()
        msg = (
            f"Smart Recovery:\n"
            f"- Fixed corrupted blocks: {report['fixed_corrupted']}\n"
            f"- Used journal: {report['used_journal']}\n"
            f"- Used snapshot: {report['used_snapshot']}\n"
            f"- Recreated files: {', '.join(report['recreated_files']) if report['recreated_files'] else 'None'}"
        )
        QMessageBox.information(self, "Smart Recovery Report", msg)
        self.update_info()


class OptimizationPage(QWidget):
    def __init__(self, disk: VirtualDisk, optimizer: OptimizationEngine, parent=None):
        super().__init__(parent)
        self.disk = disk
        self.optimizer = optimizer

        layout = QVBoxLayout(self)
        title = QLabel("Optimization, Cache & Benchmark")
        title.setFont(QFont("Segoe UI", 16, QFont.Bold))
        layout.addWidget(title)

        self.lbl_frag = QLabel()
        layout.addWidget(self.lbl_frag)

        buttons = QHBoxLayout()
        self.btn_defrag = QPushButton("Run Defragmentation")
        self.btn_cache = QPushButton("Build Cache (Top 3)")
        self.btn_hotcold = QPushButton("Analyze Hot/Cold Files")
        self.btn_bench = QPushButton("Run Auto Benchmark")

        buttons.addWidget(self.btn_defrag)
        buttons.addWidget(self.btn_cache)
        buttons.addWidget(self.btn_hotcold)
        buttons.addWidget(self.btn_bench)
        buttons.addStretch()

        layout.addLayout(buttons)

        self.lbl_cache = QLabel()
        layout.addWidget(self.lbl_cache)

        self.lbl_hotcold = QLabel()
        layout.addWidget(self.lbl_hotcold)

        self.btn_defrag.clicked.connect(self.run_defrag)
        self.btn_cache.clicked.connect(self.build_cache)
        self.btn_hotcold.clicked.connect(self.show_hot_cold)
        self.btn_bench.clicked.connect(self.run_benchmark)

        self.refresh()

    def set_disk(self, disk: VirtualDisk, optimizer: OptimizationEngine):
        self.disk = disk
        self.optimizer = optimizer
        self.refresh()

    def refresh(self):
        frag = self.disk.fragmentation_ratio() * 100
        self.lbl_frag.setText(f"Current fragmentation: {frag:.1f}%")

        cached = ", ".join(self.disk.cache_files) if self.disk.cache_files else "None"
        self.lbl_cache.setText(f"Cached files: {cached} | Cache hits: {self.disk.cache_hits}")

    def run_defrag(self):
        result = self.optimizer.defragment()
        QMessageBox.information(
            self,
            "Defragmentation",
            f"Moved {result['moved_blocks']} blocks across {result['files']} files."
        )
        self.refresh()

    def build_cache(self):
        r = self.optimizer.build_cache(top_n=3)
        QMessageBox.information(
            self,
            "Cache Built",
            f"Cached files: {', '.join(r['cached_files']) if r['cached_files'] else 'None'}"
        )
        self.refresh()

    def show_hot_cold(self):
        r = self.optimizer.analyze_hot_cold()
        hot = ", ".join(r["hot"]) if r["hot"] else "None"
        cold = ", ".join(r["cold"]) if r["cold"] else "None"
        self.lbl_hotcold.setText(f"Hot files: {hot}\nCold files: {cold}")

    def run_benchmark(self):
        # simple benchmark: create & read many files before and after defrag
        before_reads = 0.0
        after_reads = 0.0

        temp_names = []
        for i in range(20):
            fname = f"bench_{i}"
            size = random.randint(3, 10)
            if self.disk.create_file(fname, size, "bin"):
                temp_names.append(fname)
                before_reads += self.disk.read_file(fname)

        # defrag
        self.optimizer.defragment()

        for fname in temp_names:
            after_reads += self.disk.read_file(fname)

        QMessageBox.information(
            self,
            "Benchmark Complete",
            f"Total read time BEFORE optimization: {before_reads:.2f} ms\n"
            f"Total read time AFTER optimization: {after_reads:.2f} ms\n"
            f"(Lower is better)"
        )
        self.refresh()


class LogsPage(QWidget):
    def __init__(self, disk: VirtualDisk, parent=None):
        super().__init__(parent)
        self.disk = disk

        layout = QVBoxLayout(self)
        title = QLabel("Logs, Timeline & Report Export")
        title.setFont(QFont("Segoe UI", 16, QFont.Bold))
        layout.addWidget(title)

        btn_row = QHBoxLayout()
        self.btn_export_txt = QPushButton("Export Logs (.txt)")
        self.btn_export_html = QPushButton("Export HTML Report")
        self.btn_timeline = QPushButton("Show System Timeline")

        btn_row.addWidget(self.btn_export_txt)
        btn_row.addWidget(self.btn_export_html)
        btn_row.addWidget(self.btn_timeline)
        btn_row.addStretch()
        layout.addLayout(btn_row)

        self.text = QTextEdit()
        self.text.setReadOnly(True)
        layout.addWidget(self.text)

        self.btn_export_txt.clicked.connect(self.export_logs_txt)
        self.btn_export_html.clicked.connect(self.export_html_report)
        self.btn_timeline.clicked.connect(self.show_timeline)

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh)
        self.timer.start(3000)
        self.refresh()

    def set_disk(self, disk: VirtualDisk):
        self.disk = disk
        self.refresh()

    def refresh(self):
        self.text.setPlainText("\n".join(self.disk.logs))

    def export_logs_txt(self):
        path, _ = QFileDialog.getSaveFileName(self, "Save Logs", "logs.txt", "Text Files (*.txt)")
        if not path:
            return
        with open(path, "w", encoding="utf-8") as f:
            f.write("\n".join(self.disk.logs))
        QMessageBox.information(self, "Export", f"Logs exported to {path}")

    def export_html_report(self):
        path, _ = QFileDialog.getSaveFileName(self, "Save Report", "fs_report.html", "HTML Files (*.html)")
        if not path:
            return

        frag = self.disk.fragmentation_ratio() * 100
        used = self.disk.used_ratio() * 100
        risk = self.disk.predict_failure_risk()

        html = "<html><head><title>File System Report</title></head><body>"
        html += "<h1>File System Recovery & Optimization Tool - Report</h1>"
        html += f"<p><b>Disk Name:</b> {self.disk.name}</p>"
        html += f"<p><b>Used Space:</b> {used:.1f}%</p>"
        html += f"<p><b>Fragmentation:</b> {frag:.1f}%</p>"
        html += f"<p><b>Failure Risk:</b> {risk}</p>"
        html += "<h2>Logs</h2><pre>"
        html += "\n".join(self.disk.logs)
        html += "</pre></body></html>"

        with open(path, "w", encoding="utf-8") as f:
            f.write(html)

        QMessageBox.information(self, "Export", f"HTML report exported to {path}")

    def show_timeline(self):
        timeline = self.disk.get_timeline()
        if not timeline:
            QMessageBox.information(self, "Timeline", "No journal entries yet.")
            return
        lines = []
        for entry in timeline:
            t = entry["time"].strftime("%H:%M:%S")
            lines.append(f"{t} - {entry['op']} {entry['file']} ({entry['size']} blocks)")
        QMessageBox.information(self, "System Timeline", "\n".join(lines))


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("File System Recovery & Optimization Tool - Mega Project")
        self.setMinimumSize(1250, 780)

        self.disks: List[VirtualDisk] = []
        self.recoveries: List[RecoveryEngine] = []
        self.optimizers: List[OptimizationEngine] = []

        self.add_new_disk("Disk A", 256)
        self.add_new_disk("Disk B", 196)
        self.current_index = 0

        central = QWidget()
        main_layout = QHBoxLayout(central)
        self.setCentralWidget(central)

        sidebar_frame = QFrame()
        sidebar_frame.setFrameShape(QFrame.StyledPanel)
        sidebar_layout = QVBoxLayout(sidebar_frame)

        app_title = QLabel("FS Recovery Tool")
        app_title.setFont(QFont("Segoe UI", 16, QFont.Bold))
        app_title.setAlignment(Qt.AlignCenter)
        sidebar_layout.addWidget(app_title)

        disk_row = QHBoxLayout()
        disk_row.addWidget(QLabel("Disk:"))
        self.disk_combo = QComboBox()
        for d in self.disks:
            self.disk_combo.addItem(d.name)
        disk_row.addWidget(self.disk_combo)
        btn_add_disk = QPushButton("+")
        disk_row.addWidget(btn_add_disk)
        sidebar_layout.addLayout(disk_row)

        self.menu = QListWidget()
        self.menu.addItems(["Dashboard", "Files", "Disk View", "Crash & Recovery", "Optimization", "Logs"])
        sidebar_layout.addWidget(self.menu)
        sidebar_layout.addStretch()

        self.pages = QStackedWidget()

        cur_disk = self.disks[self.current_index]
        cur_rec = self.recoveries[self.current_index]
        cur_opt = self.optimizers[self.current_index]

        self.page_dashboard = DashboardPage(cur_disk)
        self.page_files = FilesPage(cur_disk)
        self.page_disk = DiskViewPage(cur_disk)
        self.page_crash = CrashRecoveryPage(cur_disk, cur_rec)
        self.page_opt = OptimizationPage(cur_disk, cur_opt)
        self.page_logs = LogsPage(cur_disk)

        self.pages.addWidget(self.page_dashboard)
        self.pages.addWidget(self.page_files)
        self.pages.addWidget(self.page_disk)
        self.pages.addWidget(self.page_crash)
        self.pages.addWidget(self.page_opt)
        self.pages.addWidget(self.page_logs)

        self.menu.currentRowChanged.connect(self.pages.setCurrentIndex)
        self.menu.setCurrentRow(0)

        self.disk_combo.currentIndexChanged.connect(self.change_disk)
        btn_add_disk.clicked.connect(self.create_disk_dialog)

        main_layout.addWidget(sidebar_frame, 1)
        main_layout.addWidget(self.pages, 4)

        self.setStyleSheet("""
        QMainWindow {
            background-color: #020617;
            color: #e5e7eb;
        }
        QLabel {
            color: #e5e7eb;
        }
        QListWidget {
            background-color: #020617;
            color: #e5e7eb;
            border: none;
        }
        QListWidget::item {
            padding: 8px;
        }
        QListWidget::item:selected {
            background-color: #1d4ed8;
            color: white;
        }
        QTableWidget {
            background-color: #020617;
            color: #e5e7eb;
            gridline-color: #1f2937;
        }
        QTextEdit {
            background-color: #020617;
            color: #e5e7eb;
        }
        QLineEdit, QSpinBox, QComboBox {
            background-color: #020617;
            color: #e5e7eb;
            border: 1px solid #374151;
            border-radius: 4px;
            padding: 4px;
        }
        QPushButton {
            background-color: #1d4ed8;
            color: white;
            border-radius: 6px;
            padding: 6px 10px;
        }
        QPushButton:hover {
            background-color: #2563eb;
        }
        QFrame {
            background-color: #020617;
        }
        """)

    def add_new_disk(self, name: str, blocks: int):
        d = VirtualDisk(name, total_blocks=blocks, block_size_kb=4)
        d.capture_stats()
        self.disks.append(d)
        self.recoveries.append(RecoveryEngine(d))
        self.optimizers.append(OptimizationEngine(d))

    def change_disk(self, index: int):
        if index < 0 or index >= len(self.disks):
            return
        self.current_index = index
        disk = self.disks[index]
        rec = self.recoveries[index]
        opt = self.optimizers[index]

        self.page_dashboard.set_disk(disk)
        self.page_files.set_disk(disk)
        self.page_disk.set_disk(disk)
        self.page_crash.set_disk(disk, rec)
        self.page_opt.set_disk(disk, opt)
        self.page_logs.set_disk(disk)

    def create_disk_dialog(self):
        count = len(self.disks) + 1
        name = f"Disk {chr(ord('A') + count - 1)}"
        blocks = 256
        self.add_new_disk(name, blocks)
        self.disk_combo.addItem(name)
        QMessageBox.information(self, "New Disk", f"Created new disk: {name} ({blocks} blocks)")
