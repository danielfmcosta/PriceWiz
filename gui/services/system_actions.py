from models.app_state import AppState


class SystemActions:
    def __init__(self, app_state: AppState) -> None:
        self.app_state = app_state

    def toggle_audio_alerts(self) -> bool:
        return self.app_state.toggle_audio_alerts()

    def is_audio_alerts_enabled(self) -> bool:
        return self.app_state.is_audio_alerts_enabled()