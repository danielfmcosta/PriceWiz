from __future__ import annotations

import json
import socket
import threading
from pathlib import Path
from typing import Any

from PySide6.QtCore import QObject, Signal


class SocketClient(QObject):
    """UNIX socket client for GUI <-> Calculation communication.

    This client maintains a persistent connection to the Calculation block,
    sends JSON requests, and emits parsed JSON payloads back to the GUI layer.

    Assumption for current implementation:
    - messages are newline-delimited JSON objects
    - one JSON object per line

    If the real protocol uses a different framing strategy, only the receive
    loop/parsing logic should need to change.
    """

    payload_received = Signal(dict)
    connected = Signal()
    disconnected = Signal()
    error_occurred = Signal(str)

    def __init__(
        self,
        socket_path: str,
        timeout_seconds: float = 2.0,
    ) -> None:
        super().__init__()

        self.socket_path = str(Path(socket_path).expanduser())
        self.timeout_seconds = timeout_seconds

        self._socket: socket.socket | None = None
        self._reader_thread: threading.Thread | None = None
        self._running = False
        self._lock = threading.Lock()

    def connect_to_server(self) -> bool:
        """Connect to the UNIX socket and start the receive loop."""
        with self._lock:
            if self._socket is not None:
                return True

            try:
                client = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
                client.settimeout(self.timeout_seconds)
                client.connect(self.socket_path)
                client.settimeout(None)

                self._socket = client
                self._running = True

                self._reader_thread = threading.Thread(
                    target=self._receive_loop,
                    daemon=True,
                )
                self._reader_thread.start()

                self.connected.emit()
                return True

            except FileNotFoundError:
                self.error_occurred.emit(
                    f"UNIX socket not found: {self.socket_path}"
                )
            except ConnectionRefusedError:
                self.error_occurred.emit(
                    f"Connection refused for socket: {self.socket_path}"
                )
            except OSError as exc:
                self.error_occurred.emit(
                    f"Failed to connect to UNIX socket: {exc}"
                )

            self._socket = None
            self._running = False
            return False

    def disconnect_from_server(self) -> None:
        """Close the socket connection and stop the receive loop."""
        with self._lock:
            self._running = False

            if self._socket is not None:
                try:
                    self._socket.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass

                try:
                    self._socket.close()
                except OSError:
                    pass

                self._socket = None

        self.disconnected.emit()

    def is_connected(self) -> bool:
        return self._socket is not None

    def send_request(self, request: dict[str, Any] | None = None) -> bool:
        """Send a JSON request to the Calculation block.

        If no request is provided, a default request is used for the Price Window.
        """
        if request is None:
            request = self.default_price_window_request()

        encoded = (json.dumps(request) + "\n").encode("utf-8")

        with self._lock:
            if self._socket is None:
                self.error_occurred.emit(
                    "Cannot send request: socket is not connected."
                )
                return False

            try:
                self._socket.sendall(encoded)
                return True
            except OSError as exc:
                self.error_occurred.emit(f"Failed to send request: {exc}")
                self.disconnect_from_server()
                return False

    @staticmethod
    def default_price_window_request() -> dict[str, Any]:
        """Default request for the Price Window.

        Adjust this if the Calculation block expects a different request format.
        """
        return {
            "window": "price_window",
            "action": "get_state",
        }

    def _receive_loop(self) -> None:
        """Background receive loop for newline-delimited JSON messages."""
        buffer = ""

        while self._running:
            try:
                if self._socket is None:
                    break

                chunk = self._socket.recv(4096)

                if not chunk:
                    self.error_occurred.emit("Socket connection closed by server.")
                    break

                buffer += chunk.decode("utf-8")

                while "\n" in buffer:
                    raw_message, buffer = buffer.split("\n", 1)
                    raw_message = raw_message.strip()

                    if not raw_message:
                        continue

                    self._handle_raw_message(raw_message)

            except OSError as exc:
                if self._running:
                    self.error_occurred.emit(f"Socket receive error: {exc}")
                break
            except UnicodeDecodeError as exc:
                self.error_occurred.emit(f"Invalid UTF-8 data received: {exc}")
            except Exception as exc:
                self.error_occurred.emit(f"Unexpected socket client error: {exc}")

        self.disconnect_from_server()

    def _handle_raw_message(self, raw_message: str) -> None:
        """Parse one raw JSON message and emit it."""
        try:
            parsed = json.loads(raw_message)
        except json.JSONDecodeError as exc:
            self.error_occurred.emit(
                f"Received invalid JSON payload: {exc}"
            )
            return

        if not isinstance(parsed, dict):
            self.error_occurred.emit(
                "Received JSON payload is not an object/dictionary."
            )
            return

        self.payload_received.emit(parsed)