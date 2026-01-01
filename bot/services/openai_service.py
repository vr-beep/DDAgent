"""OpenAI service for vision and text processing."""

import asyncio
import base64
import re
from typing import Optional

from openai import AsyncOpenAI

from utils.logging import get_logger

logger = get_logger(__name__)


class OpenAIService:
    """Service for OpenAI API interactions."""

    def __init__(self, api_key: str, model: str = "gpt-4o-mini"):
        """Initialize OpenAI service.

        Args:
            api_key: OpenAI API key
            model: Model to use
        """
        self.client = AsyncOpenAI(api_key=api_key)
        self.model = model
        self.timeout = 30  # seconds

    async def extract_amount_from_image(
        self, image_bytes: bytes, content_type: str = "image/jpeg"
    ) -> Optional[int]:
        """Extract payment amount from image using vision.

        Args:
            image_bytes: Image data
            content_type: MIME type of image

        Returns:
            Amount in cents or None if extraction failed
        """
        try:
            # Encode image to base64
            base64_image = base64.b64encode(image_bytes).decode("utf-8")

            response = await asyncio.wait_for(
                self.client.chat.completions.create(
                    model=self.model,
                    messages=[
                        {
                            "role": "user",
                            "content": [
                                {
                                    "type": "text",
                                    "text": (
                                        "This is a payment confirmation screenshot. "
                                        "Extract the payment amount. "
                                        "Reply with ONLY the amount as a number with no currency symbols. "
                                        "For example: 2200.00 or 1500. "
                                        "If you cannot find an amount, reply with: UNABLE"
                                    ),
                                },
                                {
                                    "type": "image_url",
                                    "image_url": {
                                        "url": f"data:{content_type};base64,{base64_image}",
                                        "detail": "low",  # Faster processing
                                    },
                                },
                            ],
                        }
                    ],
                    max_tokens=50,
                ),
                timeout=self.timeout,
            )

            result = response.choices[0].message.content.strip()
            logger.debug("vision_response", result=result)

            if "UNABLE" in result.upper():
                return None

            # Parse the amount
            return self._parse_amount(result)

        except asyncio.TimeoutError:
            logger.warning("openai_vision_timeout")
            return None
        except Exception as e:
            logger.error("openai_vision_error", error=str(e))
            return None

    def _parse_amount(self, text: str) -> Optional[int]:
        """Parse amount string to cents.

        Args:
            text: Amount text (e.g., "2200.00", "$2,200", "2200")

        Returns:
            Amount in cents or None
        """
        try:
            # Remove currency symbols and commas
            cleaned = re.sub(r"[$€₽,\s]", "", text)

            # Try to parse as float
            amount = float(cleaned)

            # Convert to cents
            cents = int(amount * 100)

            if cents <= 0:
                return None

            return cents

        except (ValueError, TypeError):
            return None

    async def infer_gender(self, first_name: str) -> tuple[str, float]:
        """Infer gender from a Slavic name.

        Args:
            first_name: First name to analyze

        Returns:
            Tuple of (gender, confidence) where gender is 'male', 'female', or 'unknown'
            and confidence is 0.0 to 1.0
        """
        try:
            response = await asyncio.wait_for(
                self.client.chat.completions.create(
                    model=self.model,
                    messages=[
                        {
                            "role": "system",
                            "content": (
                                "You are an expert in Slavic names (Russian, Ukrainian, etc). "
                                "Given a first name, determine the most likely gender. "
                                "Reply with EXACTLY one of these formats:\n"
                                "MALE 0.95\n"
                                "FEMALE 0.90\n"
                                "UNKNOWN 0.5\n"
                                "The number is your confidence from 0.0 to 1.0."
                            ),
                        },
                        {
                            "role": "user",
                            "content": f"Name: {first_name}",
                        },
                    ],
                    max_tokens=20,
                ),
                timeout=self.timeout,
            )

            result = response.choices[0].message.content.strip().upper()
            logger.debug("gender_inference", name=first_name, result=result)

            return self._parse_gender_response(result)

        except asyncio.TimeoutError:
            logger.warning("openai_gender_timeout", name=first_name)
            return ("unknown", 0.0)
        except Exception as e:
            logger.error("openai_gender_error", name=first_name, error=str(e))
            return ("unknown", 0.0)

    def _parse_gender_response(self, response: str) -> tuple[str, float]:
        """Parse gender inference response.

        Args:
            response: Response like "MALE 0.95"

        Returns:
            Tuple of (gender, confidence)
        """
        parts = response.split()
        if len(parts) < 2:
            return ("unknown", 0.0)

        gender = parts[0].lower()
        if gender not in ("male", "female"):
            gender = "unknown"

        try:
            confidence = float(parts[1])
            confidence = max(0.0, min(1.0, confidence))
        except ValueError:
            confidence = 0.5

        return (gender, confidence)

    async def generate_monthly_greeting(self, month: int) -> str:
        """Generate a contextual monthly greeting.

        Args:
            month: Month number (1-12)

        Returns:
            Greeting text in Russian
        """
        month_names = {
            1: "январь",
            2: "февраль",
            3: "март",
            4: "апрель",
            5: "май",
            6: "июнь",
            7: "июль",
            8: "август",
            9: "сентябрь",
            10: "октябрь",
            11: "ноябрь",
            12: "декабрь",
        }

        try:
            response = await asyncio.wait_for(
                self.client.chat.completions.create(
                    model=self.model,
                    messages=[
                        {
                            "role": "system",
                            "content": (
                                "You are writing a short, friendly greeting in Russian "
                                "for a coliving community. Keep it casual and warm. "
                                "Add a relevant emoji. 1-2 sentences max. "
                                "If it's a holiday month, you can mention it briefly."
                            ),
                        },
                        {
                            "role": "user",
                            "content": f"Write a greeting for {month_names.get(month, 'month')}",
                        },
                    ],
                    max_tokens=100,
                ),
                timeout=self.timeout,
            )

            return response.choices[0].message.content.strip()

        except Exception as e:
            logger.warning("greeting_generation_failed", error=str(e))
            # Fallback greetings
            fallbacks = {
                1: "Всем привет и с Новым годом! 🎄",
                12: "Всем привет и с наступающим! 🎄",
            }
            return fallbacks.get(month, "Всем привет! 👋")
