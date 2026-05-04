from __future__ import annotations

import json
import socket
from pathlib import Path
from typing import Any

from PySide6.QtCore import QObject, Signal


class SocketClient(QObject):
        """UNIX socket client for GUI <-> Calculation communication.

        Request-response model:
        - open socket
        - send one request
        - read one newline-delimited JSON response
        - close socket
        """

        payload_received = Signal(dict)
        error_occurred = Signal(str)

        def __init__(
                self,
                socket_path: str,
                timeout_seconds: float = 2.0,
        ) -> None:
                super().__init__()
                self.socket_path = str(Path(socket_path).expanduser())
                self.timeout_seconds = timeout_seconds

        def request_payload(
                self,
                request: dict[str, Any] | None = None,
        ) -> bool:
                """Perform one complete request-response exchange with the backend."""
                if request is None:
                        request = self.default_price_window_request()

                encoded = (
                        json.dumps(request) + "\n"
                ).encode("utf-8")

                try:
                        client = socket.socket(
                                socket.AF_UNIX,
                                socket.SOCK_STREAM,
                        )
                        client.settimeout(self.timeout_seconds)
                        client.connect(self.socket_path)

                        try:
                                client.sendall(encoded)
                                raw_message = self._receive_one_message(client)
                        finally:
                                try:
                                        client.close()
                                except OSError:
                                        pass

                        parsed = self._parse_message(raw_message)

                        if parsed is None:
                                return False

                        self.payload_received.emit(parsed)
                        return True

                except FileNotFoundError:
                        self.error_occurred.emit(
                                f"UNIX socket not found: {self.socket_path}"
                        )

                except ConnectionRefusedError:
                        self.error_occurred.emit(
                                f"Connection refused for socket: "
                                f"{self.socket_path}"
                        )

                except socket.timeout:
                        self.error_occurred.emit(
                                "Socket request timed out."
                        )

                except OSError as exc:
                        self.error_occurred.emit(
                                f"Failed to communicate with UNIX socket: {exc}"
                        )

                return False

        @staticmethod
        def default_price_window_request() -> dict[str, Any]:
                return {
                        "window": "price_window",
                        "action": "get_state",
                }

        def _receive_one_message(self, client: socket.socket) -> str:
                """Read until one newline-delimited JSON message is received."""
                buffer = ""

                while True:
                        chunk = client.recv(4096)

                        if not chunk:
                                break

                        buffer += chunk.decode("utf-8")

                        if "\n" in buffer:
                                raw_message, _ = buffer.split("\n", 1)
                                raw_message = raw_message.strip()

                                if raw_message:
                                        return raw_message

                raise OSError(
                        "Socket closed before a complete message was received."
                )

        def _parse_message(
                self,
                raw_message: str,
        ) -> dict[str, Any] | None:
                try:
                        parsed = json.loads(raw_message)

                except json.JSONDecodeError as exc:
                        self.error_occurred.emit(
                                f"Received invalid JSON payload: {exc}"
                        )
                        return None

                if not isinstance(parsed, dict):
                        self.error_occurred.emit(
                                "Received JSON payload is not an object/dictionary."
                        )
                        return None

                return parsed