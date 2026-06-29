import sys
import threading
from PySide6.QtWidgets import QApplication, QWidget, QVBoxLayout, QPushButton, QLabel
import websocket
import time

# Change this to your ESP32 AP IP and WebSocket path
ESP32_WS_URL = "ws://192.168.4.1/ws"

class ESP32GUI(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("ESP32 WebSocket Control")
        self.resize(300, 150)

        # GUI elements
        self.layout = QVBoxLayout()
        self.status_label = QLabel("Disconnected")
        self.btn_on = QPushButton("Turn LED ON")
        self.btn_off = QPushButton("Turn LED OFF")

        self.layout.addWidget(self.status_label)
        self.layout.addWidget(self.btn_on)
        self.layout.addWidget(self.btn_off)
        self.setLayout(self.layout)

        # Button callbacks
        self.btn_on.clicked.connect(lambda: self.send_command("LED_ON"))
        self.btn_off.clicked.connect(lambda: self.send_command("LED_OFF"))

        # WebSocket connection in background thread
        self.ws = None
        self.connect_ws()

    def connect_ws(self):
        def run_ws():
            while True:
                try:
                    self.ws = websocket.WebSocketApp(
                        ESP32_WS_URL,
                        on_open=self.on_open,
                        on_message=self.on_message,
                        on_close=self.on_close
                    )
                    self.ws.run_forever()
                except Exception as e:
                    print("WebSocket error:", e)
                    self.update_status(f"Error: {e}")
                    time.sleep(5)  # retry after delay

        threading.Thread(target=run_ws, daemon=True).start()

    def on_open(self, ws):
        print("Connected to ESP32 WebSocket")
        self.update_status("Connected")

    def on_message(self, ws, message):
        print("Received:", message)
        self.update_status(f"Status: {message}")

    def on_close(self, ws, close_status_code, close_msg):
        print("WebSocket closed")
        self.update_status("Disconnected")

    def send_command(self, cmd):
        if self.ws and self.ws.sock and self.ws.sock.connected:
            self.ws.send(cmd)
            print("Sent:", cmd)
        else:
            print("WebSocket not connected")
            self.update_status("WebSocket not connected")

    def update_status(self, text):
        # Ensure GUI updates happen in main thread
        self.status_label.setText(text)

if __name__ == "__main__":
    app = QApplication(sys.argv)
    gui = ESP32GUI()
    gui.show()
    sys.exit(app.exec())