class AppState:
        def __init__(self) -> None:
                self.audio_alerts_enabled = True
                self.brightness = 50

        def set_audio_alerts_enabled(self, enabled: bool) -> None:
                self.audio_alerts_enabled = enabled


        def toggle_audio_alerts(self) -> bool:
                self.audio_alerts_enabled = not self.audio_alerts_enabled
                return self.audio_alerts_enabled

        def is_audio_alerts_enabled(self) -> bool:
                return self.audio_alerts_enabled

        def get_brightness(self) -> int:
                return self.brightness

        def set_brightness(self, value: int) -> int:
                self.brightness = max(0, min(100, value))
                return self.brightness