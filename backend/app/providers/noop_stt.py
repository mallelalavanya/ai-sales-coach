class NoopSttBridge:
    async def start(self) -> None:
        return None

    async def close(self) -> None:
        return None

    async def send_twilio_media(self, track: str, payload: str) -> None:
        return None
