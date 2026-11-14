import httpx

from app.integrations.whatsapp.base import WhatsAppDeliveryResult, WhatsAppProvider


class EvolutionProvider(WhatsAppProvider):
    """Evolution API adapter implementing WhatsAppProvider."""

    def __init__(self, base_url: str, api_key: str, instance_name: str) -> None:
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.instance_name = instance_name

    async def send_message(self, recipient: str, text: str) -> WhatsAppDeliveryResult:
        if not self.base_url or not self.api_key or not self.instance_name:
            return WhatsAppDeliveryResult(
                success=False,
                provider="evolution",
                error="Evolution API is not configured.",
            )

        url = f"{self.base_url}/message/sendText/{self.instance_name}"
        headers = {"apikey": self.api_key}
        payload = {"number": recipient, "text": text}

        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                response = await client.post(url, json=payload, headers=headers)
                response.raise_for_status()
                data = response.json()
                return WhatsAppDeliveryResult(
                    success=True,
                    provider="evolution",
                    external_message_id=str(data.get("key", {}).get("id", "")),
                )
        except httpx.HTTPError as exc:
            return WhatsAppDeliveryResult(
                success=False,
                provider="evolution",
                error=str(exc),
            )

    async def send_to_contact(self, phone: str, text: str) -> WhatsAppDeliveryResult:
        return await self.send_message(recipient=phone, text=text)

    async def send_to_group(self, group_id: str, text: str) -> WhatsAppDeliveryResult:
        return await self.send_message(recipient=group_id, text=text)

