"""
Startup environment check dialog.

Shows a modal dialog after splash animation, before main window.
Displays check results and lets user fix or skip.
"""

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QFrame, QScrollArea, QWidget, QSizePolicy,
)
from PyQt6.QtGui import QGuiApplication


def show_startup_env_dialog(items, auto_fix_func=None):
    """
    Show a modal environment check dialog.

    Args:
        items: list of EnvCheckItem from env_check.check_environment()
        auto_fix_func: optional callable that takes items list and returns updated items

    Blocks until user closes the dialog (after fixing or skipping).
    """
    dialog = QDialog()
    dialog.setWindowTitle("Quill - 环境检测")
    dialog.setFixedSize(480, 480)
    dialog.setWindowFlags(
        Qt.WindowType.FramelessWindowHint
        | Qt.WindowType.Dialog
    )
    dialog.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)

    # 当前检测项（可被 auto_fix 更新）
    current_items = list(items)

    # 外层透明容器
    outer = QFrame()
    outer.setStyleSheet("""
        QFrame#mainContainer {
            background: #1a1a2e;
            border-radius: 16px;
            border: 1px solid #2a2a4e;
        }
    """)
    outer.setObjectName("mainContainer")

    layout = QVBoxLayout(dialog)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.addWidget(outer)

    inner = QVBoxLayout(outer)
    inner.setContentsMargins(32, 28, 32, 24)
    inner.setSpacing(0)

    # --- 标题区 ---
    title = QLabel("环境检测")
    title.setStyleSheet("color: #DF6F2A; font-size: 22px; font-weight: bold; background: transparent; border: none;")
    title.setAlignment(Qt.AlignmentFlag.AlignCenter)
    inner.addWidget(title)

    subtitle = QLabel("部分组件需要修复才能正常使用")
    subtitle.setStyleSheet("color: #888; font-size: 12px; background: transparent; border: none;")
    subtitle.setAlignment(Qt.AlignmentFlag.AlignCenter)
    inner.addWidget(subtitle)

    inner.addSpacing(16)

    # --- 检测项列表（可滚动） ---
    scroll = QScrollArea()
    scroll.setWidgetResizable(True)
    scroll.setFrameShape(QFrame.Shape.NoFrame)
    scroll.setStyleSheet("""
        QScrollArea { background: #20203a; border: none; border-radius: 10px; }
        QScrollArea > QWidget > QWidget { background: #20203a; }
    """)
    # Force viewport background so the list area is never pure black
    scroll.viewport().setStyleSheet("background: #20203a; border-radius: 10px;")

    list_widget = QWidget()
    list_widget.setStyleSheet("background: #20203a;")
    list_layout = QVBoxLayout(list_widget)
    list_layout.setContentsMargins(10, 10, 10, 10)
    list_layout.setSpacing(6)

    icons = {"ok": "✓", "warning": "⚠", "error": "✗", "checking": "○"}
    colors = {"ok": "#4CAF50", "warning": "#FF9800", "error": "#F44336", "checking": "#888"}

    def rebuild_list():
        # 清空旧项
        while list_layout.count():
            child = list_layout.takeAt(0)
            if child.widget():
                child.widget().deleteLater()

        # --- 兜底：空列表时显示占位行，避免全黑 ---
        if not current_items:
            placeholder = QFrame()
            placeholder.setStyleSheet("""
                QFrame { background: #252548; border-radius: 10px; border: none; }
            """)
            phl = QHBoxLayout(placeholder)
            phl.setContentsMargins(12, 14, 12, 14)
            phl.setSpacing(10)
            picon = QLabel("ℹ")
            picon.setStyleSheet(
                "color: #6a6aff; font-size: 14px; font-weight: bold; "
                "background: #2a2a52; border-radius: 12px; border: 1.5px solid #4a4a8a;"
            )
            picon.setFixedSize(24, 24)
            picon.setAlignment(Qt.AlignmentFlag.AlignCenter)
            phl.addWidget(picon)
            pname = QLabel("暂无检测结果")
            pname.setStyleSheet("color: #999; font-size: 13px; background: transparent; border: none;")
            phl.addWidget(pname)
            phl.addStretch()
            list_layout.addWidget(placeholder)
            list_layout.addStretch()
            scroll.setWidget(list_widget)
            return

        for item in current_items:
            row = QFrame()
            row.setStyleSheet(f"""
                QFrame {{
                    background: {colors.get(item.status, '#888')}15;
                    border-radius: 10px;
                    border: none;
                }}
            """)
            hl = QHBoxLayout(row)
            hl.setContentsMargins(12, 10, 12, 10)
            hl.setSpacing(10)

            icon_lbl = QLabel(icons.get(item.status, "○"))
            icon_lbl.setStyleSheet(
                f"color: {colors.get(item.status, '#888')}; font-size: 16px; font-weight: bold; "
                f"background: white; border-radius: 12px; border: 1.5px solid {colors.get(item.status, '#888')};"
            )
            icon_lbl.setFixedSize(24, 24)
            icon_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            hl.addWidget(icon_lbl)

            name_lbl = QLabel(item.name)
            name_lbl.setStyleSheet("color: #ddd; font-size: 14px; background: transparent; border: none;")
            hl.addWidget(name_lbl)

            hl.addStretch()

            if item.detail:
                detail_lbl = QLabel(item.detail)
                detail_lbl.setStyleSheet("color: #888; font-size: 12px; background: transparent; border: none;")
                hl.addWidget(detail_lbl)

            list_layout.addWidget(row)

        list_layout.addStretch()
        scroll.setWidget(list_widget)

    rebuild_list()
    inner.addWidget(scroll)

    inner.addSpacing(16)

    # --- 状态汇总 ---
    status_label = QLabel()

    def update_status():
        has_errors = any(i.status == "error" for i in current_items)
        has_warnings = any(i.status == "warning" for i in current_items)
        if has_errors:
            status_label.setText("⚠ 存在严重问题，建议修复后再使用")
            status_label.setStyleSheet("color: #F44336; font-size: 13px; background: transparent; border: none;")
        elif has_warnings:
            status_label.setText("⚠ 有可优化项，可选择性修复")
            status_label.setStyleSheet("color: #FF9800; font-size: 13px; background: transparent; border: none;")
        else:
            status_label.setText("✓ 全部正常")
            status_label.setStyleSheet("color: #4CAF50; font-size: 13px; background: transparent; border: none;")

    update_status()
    status_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
    inner.addWidget(status_label)

    inner.addSpacing(16)

    # --- 按钮区 ---
    btn_row = QHBoxLayout()
    btn_row.setSpacing(10)

    # 一键修复按钮
    fix_btn = QPushButton("一键修复")
    fix_btn.setStyleSheet("""
        QPushButton {
            background: #DF6F2A;
            color: white;
            border: none;
            border-radius: 8px;
            padding: 10px 24px;
            font-size: 14px;
            font-weight: bold;
        }
        QPushButton:hover { background: #E88040; }
        QPushButton:disabled { background: #555; color: #999; }
    """)
    fix_btn.setFixedHeight(40)
    fix_btn.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    # 继续按钮
    continue_btn = QPushButton("跳过，继续使用")
    continue_btn.setStyleSheet("""
        QPushButton {
            background: transparent;
            color: #888;
            border: 1px solid #444;
            border-radius: 8px;
            padding: 10px 20px;
            font-size: 13px;
        }
        QPushButton:hover { color: #ddd; border-color: #666; }
    """)
    continue_btn.setFixedHeight(40)

    def do_fix():
        if auto_fix_func:
            fix_btn.setText("修复中...")
            fix_btn.setEnabled(False)
            continue_btn.setEnabled(False)
            dialog.repaint()
            QGuiApplication.processEvents()
            try:
                fixed = auto_fix_func(current_items)
                # --- 兜底：确保 auto_fix 返回合法且非空的 items ---
                if fixed is None:
                    # 不返回结果时保留当前 items（可能是原地修改）
                    pass
                elif isinstance(fixed, list) and len(fixed) > 0:
                    current_items.clear()
                    current_items.extend(fixed)
                else:
                    # 返回了空列表或非法类型，保留原 items 不变
                    # （避免空列表导致列表区域清空后无内容）
                    pass
                rebuild_list()
                update_status()
                # --- 修复完成后联动更新按钮 ---
                has_issues = any(i.status in ("error", "warning") for i in current_items)
                if not has_issues:
                    fix_btn.setVisible(False)
                    continue_btn.setText("启动 Quill →")
                else:
                    fix_btn.setVisible(True)
                    fix_btn.setText("重新修复")
                    continue_btn.setText("跳过，继续使用")
            except Exception as e:
                status_label.setText(f"修复出错: {e}")
                status_label.setStyleSheet("color: #F44336; font-size: 12px; background: transparent; border: none;")
                rebuild_list()
            finally:
                fix_btn.setEnabled(True)
                continue_btn.setEnabled(True)

    fix_btn.clicked.connect(do_fix)

    def do_continue():
        # 如果全部正常了，改按钮文字为"启动 Quill"
        dialog.accept()

    continue_btn.clicked.connect(do_continue)

    btn_row.addWidget(fix_btn)
    btn_row.addWidget(continue_btn)
    inner.addLayout(btn_row)

    # 如果全部正常，隐藏修复按钮，改"继续"为"启动"
    has_issues = any(i.status in ("error", "warning") for i in current_items)
    if not has_issues:
        fix_btn.setVisible(False)
        continue_btn.setText("启动 Quill →")

    # 居中显示
    screen = QGuiApplication.primaryScreen().geometry()
    dialog.move(
        (screen.width() - dialog.width()) // 2,
        (screen.height() - dialog.height()) // 2,
    )

    dialog.exec()
