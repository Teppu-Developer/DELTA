# =====================================================================
# pet/chat_box.py  -  the text box that opens under the pet
# =====================================================================
# Click the pet, type, press Enter. The text is sent out through the
# `sent` doorbell (the brain is listening) and the box stays open for the
# next thing. Esc, or clicking the pet again, closes it.
#
# =====================================================================

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLineEdit, QPushButton, QVBoxLayout, QWidget


class ChatBox(QWidget):
    # The small text box that opens under the pet.

    sent = Signal(str)                 # Enter was pressed with this text
    visibility_changed = Signal()

    def __init__(self, pet_name):
        # Builds the box: a text field and a Send button.

        # Step 1: A window with no border, that stays on top and has no
        #         taskbar button, so it floats beside the pet.
        super().__init__()
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Tool
                            | Qt.WindowType.WindowStaysOnTopHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setFixedWidth(300)

        # Step 2: The visible rounded box (styled as #ChatFrame in core/theme.py).
        frame = QFrame()
        frame.setObjectName("ChatFrame")
        row = QHBoxLayout(frame)
        row.setContentsMargins(10, 6, 6, 6)

        # Step 3: the text field and the Send button. Enter also sends.
        self.typing = QLineEdit()
        self.typing.setPlaceholderText(f"Tell {pet_name} something…")
        self.typing.returnPressed.connect(self.send)
        send_button = QPushButton("Send")
        send_button.setObjectName("Primary")
        send_button.clicked.connect(self.send)
        row.addWidget(self.typing, 1)
        row.addWidget(send_button)

        # Step 4: put the frame in the window.
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(frame)

    def send(self):
        # Sends what was typed (if anything) and empties the box.
        text = self.typing.text().strip()
        if text:
            self.typing.clear()
            self.sent.emit(text)

    def open(self):
        # Shows the box, ready for typing.
        self.show()
        self.raise_()
        self.activateWindow()          # so your typing goes straight in here
        self.typing.setFocus()

    def place_below(self, pet_rect, screen_area):
        # Moves the box to sit centred under the pet (or above it, if the
        # pet is at the bottom of the screen).

        # Step 1: centred, just under the pet.
        x = pet_rect.center().x() - self.width() // 2
        y = pet_rect.bottom() - 8

        # Step 2: no room below? Go above instead.
        if y + self.height() > screen_area.bottom():
            y = pet_rect.top() - self.height() + 8

        # Step 3: keep it on the screen from left to right.
        x = max(screen_area.left() + 4, min(x, screen_area.right() - self.width() - 4))
        self.move(x, y)

    def keyPressEvent(self, event):
        # Qt calls this when a key is pressed. Esc closes the box.
        if event.key() == Qt.Key.Key_Escape:
            self.hide()

    def showEvent(self, event):
        # Qt calls this when the box appears: tell the pet.
        self.visibility_changed.emit()

    def hideEvent(self, event):
        # Qt calls this when the box disappears: tell the pet.
        self.visibility_changed.emit()
