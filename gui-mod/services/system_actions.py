import os
import subprocess
import time

from models.app_state import AppState


class SystemActions:
        MIN_BRIGHTNESS_RATIO = 0.3

        KEYBOARD_DBUS_NAME = "sm.puri.OSK0"
        KEYBOARD_DBUS_PATH = "/sm/puri/OSK0"
        KEYBOARD_READY_TIMEOUT_S = 1.5

        def __init__(self, app_state: AppState) -> None:
                self.app_state = app_state

                self.backlight_path = self._detect_backlight_path()

        # ---------------- AUDIO ----------------

        def toggle_audio_alerts(self) -> bool:
                return self.app_state.toggle_audio_alerts()

        def is_audio_alerts_enabled(self) -> bool:
                return self.app_state.is_audio_alerts_enabled()

        # ---------------- BRIGHTNESS ----------------

        def _detect_backlight_path(self) -> str | None:
                base_path = "/sys/class/backlight"

                if not os.path.exists(base_path):
                        return None

                entries = os.listdir(base_path)

                if not entries:
                        return None

                return os.path.join(base_path, entries[0])

        def _read_int(self, path: str) -> int:
                with open(path, "r") as f:
                        return int(f.read().strip())

        def _brightness_floor(self, max_val: int) -> int:
                return int(max_val * self.MIN_BRIGHTNESS_RATIO)

        def _write_int(self, path: str, value: int) -> None:
                try:
                        with open(path, "w") as f:
                                f.write(str(value))

                except PermissionError:
                        print(
                                "⚠️ Permission denied writing brightness "
                                "(try sudo)"
                        )

        def get_brightness(self) -> int:
                if not self.backlight_path:
                        return self.app_state.get_brightness()

                try:
                        current = self._read_int(
                                f"{self.backlight_path}/brightness"
                        )
                        max_val = self._read_int(
                                f"{self.backlight_path}/max_brightness"
                        )

                        floor = self._brightness_floor(max_val)
                        span = max(1, max_val - floor)
                        percent = int(
                                ((current - floor) / span) * 100
                        )
                        percent = max(0, min(100, percent))
                        self.app_state.set_brightness(percent)

                        return percent

                except Exception:
                        return self.app_state.get_brightness()

        def set_brightness(self, value: int) -> int:
                value = self.app_state.set_brightness(value)

                if not self.backlight_path:
                        return value

                try:
                        max_val = self._read_int(
                                f"{self.backlight_path}/max_brightness"
                        )
                        floor = self._brightness_floor(max_val)
                        raw_value = floor + int(
                                (value / 100) * (max_val - floor)
                        )

                        self._write_int(
                                f"{self.backlight_path}/brightness",
                                raw_value,
                        )

                except Exception as e:
                        print(f"⚠️ Brightness error: {e}")

                return value

        def increase_brightness(self, step: int = 10) -> int:
                return self.set_brightness(
                        self.get_brightness() + step
                )

        def decrease_brightness(self, step: int = 10) -> int:
                return self.set_brightness(
                        self.get_brightness() - step
                )

        # ---------------- WIFI ----------------

        def is_wifi_enabled(self) -> bool:
                try:
                        result = subprocess.run(
                                ["nmcli", "radio", "wifi"],
                                capture_output=True,
                                text=True,
                                check=False,
                        )

                        return result.stdout.strip().lower() == "enabled"

                except Exception:
                        return False
        def toggle_wifi(self) -> bool:
                enabled = self.is_wifi_enabled()

                try:
                        if enabled:
                                subprocess.run(
                                        ["nmcli", "radio", "wifi", "off"],
                                        capture_output=True,
                                        text=True,
                                        check=False,
                                )
                        else:
                                subprocess.run(
                                        ["nmcli", "radio", "wifi", "on"],
                                        capture_output=True,
                                        text=True,
                                        check=False,
                                )

                except Exception as exc:
                        print(f"Wi-Fi toggle error: {exc}")

                return self.is_wifi_enabled()

        def get_current_wifi_ssid(self) -> str:
                try:
                        result = subprocess.run(
                                ["nmcli", "-t", "-f", "active,ssid", "dev", "wifi",],
                                capture_output=True,
                                text=True,
                                check=False,
                        )

                        for line in result.stdout.splitlines():
                                if line.startswith("sim:"):
                                        return line.split(":", 1)[1].strip()

                        return ""

                except Exception:
                        return ""
        
        def open_wifi_settings(self) -> bool:
                try:
                        subprocess.run(
                                ["nmcli", "radio", "wifi", "on"],
                                capture_output=True,
                                text=True,
                                check=False,
                        )

                        print("Opening nm-connection-editor...")

                        process = subprocess.Popen(
                                ["nm-connection-editor"],
                                stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE,
                                text=True,
                        )

                        return True

                except FileNotFoundError:
                        print("nm-connection-editor not found.")
                        return False

                except Exception as exc:
                        print(f"Wi-Fi settings error: {exc}")
                        return False

        # ---------------- POWER ----------------

        def shutdown_system(self) -> bool:
                try:
                        subprocess.run(
                                ["systemctl", "poweroff"],
                                capture_output=True,
                                text=True,
                                check=False,
                        )

                        return True

                except Exception as exc:
                        print(f"Shutdown error: {exc}")
                        return False

        def _keyboard_dbus_ready(self) -> bool:
                # squeekboard owns sm.puri.OSK0 only once it is fully up; the
                # DBus name lags the process by a few hundred ms after launch.
                result = subprocess.run(
                        [
                                "gdbus", "call", "--session",
                                "-d", "org.freedesktop.DBus",
                                "-o", "/org/freedesktop/DBus",
                                "-m", "org.freedesktop.DBus.NameHasOwner",
                                self.KEYBOARD_DBUS_NAME,
                        ],
                        capture_output=True,
                        text=True,
                        check=False,
                )

                return "true" in result.stdout

        def _ensure_keyboard_running(self) -> bool:
                if self._keyboard_dbus_ready():
                        return True

                running = subprocess.run(
                        ["pgrep", "-x", "squeekboard"],
                        capture_output=True,
                        check=False,
                )

                if running.returncode != 0:
                        subprocess.Popen(["squeekboard"])

                # Wait until the DBus name is owned, otherwise SetVisible races
                # the launch and silently does nothing.
                deadline = time.monotonic() + self.KEYBOARD_READY_TIMEOUT_S
                while time.monotonic() < deadline:
                        if self._keyboard_dbus_ready():
                                return True
                        time.sleep(0.1)

                print(
                        "⚠️ squeekboard did not register on D-Bus "
                        f"({self.KEYBOARD_DBUS_NAME})"
                )
                return False

        def _set_keyboard_visible(self, visible: bool) -> bool:
                result = subprocess.run(
                        [
                                "gdbus", "call", "--session",
                                "-d", self.KEYBOARD_DBUS_NAME,
                                "-o", self.KEYBOARD_DBUS_PATH,
                                "-m", f"{self.KEYBOARD_DBUS_NAME}.SetVisible",
                                "true" if visible else "false",
                        ],
                        capture_output=True,
                        text=True,
                        check=False,
                )

                if result.returncode != 0:
                        print(
                                "⚠️ Keyboard SetVisible failed: "
                                f"{result.stderr.strip()}"
                        )
                        return False

                return True

        def open_keyboard(self) -> bool:
                if not self._ensure_keyboard_running():
                        return False

                return self._set_keyboard_visible(True)

        def connect_to_wifi(
                self,
                ssid: str,
                password: str,
        ) -> tuple[bool, str]:

                try:
                        result = subprocess.run(
                                ["nmcli", "dev", "wifi", "connect", ssid, "password", password,],
                                capture_output=True,
                                text=True,
                                check=False,
                        )

                        if result.returncode == 0:
                                return (
                                        True,
                                        "Connected successfully",
                                )

                        error = result.stderr.strip()

                        if "Secrets were required" in error:
                                return (
                                        False,
                                        "Wrong password",
                                )

                        return (
                                False,
                                "Connection failed",
                        )

                except Exception:
                        return (
                                False,
                                "Wi-Fi error",
                        )
        
        def close_keyboard(self) -> bool:
                return self._set_keyboard_visible(False)
