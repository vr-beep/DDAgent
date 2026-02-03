"""OpenAI service for vision and text processing."""

import asyncio
import base64
import json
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

    async def extract_rooms_from_text(
        self, spreadsheet_text: str
    ) -> list[dict]:
        """Extract room names and rent amounts from spreadsheet text.

        Uses LLM to understand any format - Russian/English headers,
        mixed layouts, different rent formats ($2,200 or 2200 etc).

        Args:
            spreadsheet_text: Raw text from spreadsheet (CSV or similar)

        Returns:
            List of dicts with room_name and rent_amount (in cents)
        """
        try:
            response = await asyncio.wait_for(
                self.client.chat.completions.create(
                    model=self.model,
                    messages=[
                        {
                            "role": "system",
                            "content": (
                                "You are a data extraction assistant. "
                                "Extract room names and monthly rent amounts from spreadsheet data. "
                                "The data may be in Russian or English, with various formats.\n\n"
                                "Look for:\n"
                                "- Room names/identifiers (комната, room, название, etc.)\n"
                                "- Rent amounts (аренда, rent, стоимость, price, etc.)\n\n"
                                "Return ONLY valid JSON array, no explanation:\n"
                                '[{"room_name": "Room A", "rent_amount": 2200}, ...]\n\n'
                                "rent_amount should be a number in dollars (not cents).\n"
                                "If no rooms found, return: []"
                            ),
                        },
                        {
                            "role": "user",
                            "content": f"Extract rooms and rent from this data:\n\n{spreadsheet_text[:4000]}",
                        },
                    ],
                    max_tokens=1000,
                ),
                timeout=self.timeout,
            )

            result = response.choices[0].message.content.strip()
            logger.debug("rooms_extraction_response", result=result)

            # Parse JSON response
            # Handle markdown code blocks if present
            if result.startswith("```"):
                result = re.sub(r"```(?:json)?\n?", "", result)
                result = result.strip()

            rooms = json.loads(result)

            # Convert rent to cents and validate
            validated_rooms = []
            for room in rooms:
                if not room.get("room_name"):
                    continue

                rent = room.get("rent_amount", 0)
                if isinstance(rent, str):
                    rent = self._parse_amount(rent)
                    if rent:
                        rent = rent  # Already in cents from _parse_amount
                    else:
                        continue
                else:
                    rent = int(rent * 100)  # Convert dollars to cents

                if rent > 0:
                    validated_rooms.append({
                        "room_name": str(room["room_name"]).strip(),
                        "rent_amount": rent,
                    })

            logger.info(
                "rooms_extracted",
                count=len(validated_rooms),
                rooms=[r["room_name"] for r in validated_rooms],
            )

            return validated_rooms

        except asyncio.TimeoutError:
            logger.warning("openai_rooms_extraction_timeout")
            return []
        except json.JSONDecodeError as e:
            logger.error("openai_rooms_json_error", error=str(e))
            return []
        except Exception as e:
            logger.error("openai_rooms_extraction_error", error=str(e))
            return []

    async def parse_member_assignments(
        self,
        input_text: str,
        members: list[dict],
        rooms: list[dict],
    ) -> list[dict]:
        """Parse natural language member assignments.

        Takes input like:
            Slava - Believe
            Andrew - Landlord
            Anton - Friend

        And matches to actual members and rooms.

        Args:
            input_text: User's assignment text
            members: List of unclassified members [{telegram_id, first_name, telegram_username}, ...]
            rooms: List of available rooms [{name, rent_amount}, ...]

        Returns:
            List of assignments [{telegram_id, member_type, room_name}, ...]
        """
        # Build context for LLM
        members_str = "\n".join([
            f"- {m.get('first_name', '')} (@{m.get('telegram_username', '')}) [ID: {m['telegram_id']}]"
            for m in members
        ])

        rooms_str = "\n".join([
            f"- {r['name']}"
            for r in rooms
        ])

        try:
            response = await asyncio.wait_for(
                self.client.chat.completions.create(
                    model=self.model,
                    messages=[
                        {
                            "role": "system",
                            "content": (
                                "You are parsing member room assignments. "
                                "Match each line to a member and determine their assignment.\n\n"
                                "Assignment types:\n"
                                "- If assigned to a room name → type='tenant', include room_name\n"
                                "- If 'landlord' or 'owner' → type='landlord', no room\n"
                                "- If 'friend' or 'guest' → type='friend', no room\n\n"
                                "Return ONLY valid JSON array:\n"
                                '[{"telegram_id": 123, "member_type": "tenant", "room_name": "Room A"}, ...]\n\n'
                                "For landlord/friend, omit room_name field.\n"
                                "If you can't match a member or room, skip that line."
                            ),
                        },
                        {
                            "role": "user",
                            "content": (
                                f"Members:\n{members_str}\n\n"
                                f"Available rooms:\n{rooms_str}\n\n"
                                f"Assignments to parse:\n{input_text}"
                            ),
                        },
                    ],
                    max_tokens=1000,
                ),
                timeout=self.timeout,
            )

            result = response.choices[0].message.content.strip()
            logger.debug("assignment_parse_response", result=result)

            # Handle markdown code blocks
            if result.startswith("```"):
                result = re.sub(r"```(?:json)?\n?", "", result)
                result = result.strip()

            assignments = json.loads(result)

            # Validate assignments
            valid_member_ids = {m["telegram_id"] for m in members}
            valid_room_names = {r["name"].lower() for r in rooms}

            validated = []
            for a in assignments:
                if a.get("telegram_id") not in valid_member_ids:
                    continue

                member_type = a.get("member_type", "").lower()
                if member_type not in ("tenant", "friend", "landlord"):
                    continue

                # Validate room for tenants
                if member_type == "tenant":
                    room_name = a.get("room_name", "")
                    # Find matching room (case-insensitive)
                    matched_room = None
                    for r in rooms:
                        if r["name"].lower() == room_name.lower() or room_name.lower() in r["name"].lower():
                            matched_room = r["name"]
                            break
                    if not matched_room:
                        continue
                    a["room_name"] = matched_room

                validated.append({
                    "telegram_id": a["telegram_id"],
                    "member_type": member_type,
                    "room_name": a.get("room_name"),
                })

            logger.info(
                "assignments_parsed",
                count=len(validated),
            )

            return validated

        except asyncio.TimeoutError:
            logger.warning("openai_assignment_parse_timeout")
            return []
        except json.JSONDecodeError as e:
            logger.error("openai_assignment_json_error", error=str(e))
            return []
        except Exception as e:
            logger.error("openai_assignment_parse_error", error=str(e))
            return []
