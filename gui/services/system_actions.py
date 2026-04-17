import os
from models.app_state import AppState


class SystemActions:
    def __init__(self, app_state: AppState) -> None:
        self.app_state = app_state

        # detectar backlight automaticamente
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

    def _write_int(self, path: str, value: int) -> None:
        try:
            with open(path, "w") as f:
                f.write(str(value))
        except PermissionError:
            print("⚠️ Permission denied writing brightness (try sudo)")

    def get_brightness(self) -> int:
        if not self.backlight_path:
            return self.app_state.get_brightness()

        try:
            current = self._read_int(f"{self.backlight_path}/brightness")
            max_val = self._read_int(f"{self.backlight_path}/max_brightness")

            percent = int((current / max_val) * 100)
            self.app_state.set_brightness(percent)
            return percent

        except Exception:
            return self.app_state.get_brightness()

    def set_brightness(self, value: int) -> int:
        value = self.app_state.set_brightness(value)

        if not self.backlight_path:
            return value

        try:
            max_val = self._read_int(f"{self.backlight_path}/max_brightness")
            raw_value = int((value / 100) * max_val)

            self._write_int(f"{self.backlight_path}/brightness", raw_value)

        except Exception as e:
            print(f"⚠️ Brightness error: {e}")

        return value

    def increase_brightness(self, step: int = 10) -> int:
        return self.set_brightness(self.get_brightness() + step)

    def decrease_brightness(self, step: int = 10) -> int:
        return self.set_brightness(self.get_brightness() - step)