class AppState:
    def __init__(self) -> None:
        self.audio_alerts_enabled = True

    def set_audio_alerts_enabled(self, enabled: bool) -> None:
        self.audio_alerts_enabled = enabled

    def toggle_audio_alerts(self) -> bool:
        self.audio_alerts_enabled = not self.audio_alerts_enabled
        return self.audio_alerts_enabled

    def is_audio_alerts_enabled(self) -> bool:
        return self.audio_alerts_enabled