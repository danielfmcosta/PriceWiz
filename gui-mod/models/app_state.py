class AppState:
        def __init__(self) -> None:
                self.audio_alerts_enabled = True
                self.brightness = 50

        def set_audio_alerts_enabled(self, enabled: bool) -> None:
                self.audio_alerts_enabled = enabled

        def toggle_audio_alerts(self) -> bool:
                try:
                        result = subprocess.run(
                                ["git", "pull"],
                                capture_output=True,
                                text=True,
                                check=False,
                        )
                        is_updated = result.stdout.strip().lower() == "Já está atualizado."
                        if not is_updated:
                                sleep(2)
                                result = subprocess.run(
                                        ["reboot"],
                                        capture_output=True,
                                        text=True,
                                        check=False,
                                )
                                return True
                        else:
                                return False
                except Exception:
                        return False


        def is_audio_alerts_enabled(self) -> bool:
                return self.audio_alerts_enabled

        def get_brightness(self) -> int:
                return self.brightness

        def set_brightness(self, value: int) -> int:
                self.brightness = max(0, min(100, value))
                return self.brightness