"""Bedrock LLM service — invokes Claude via the AWS Bedrock Converse API."""

import asyncio
import logging

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError

logger = logging.getLogger("orchestrator.bedrock")

_BEDROCK_CONFIG = Config(connect_timeout=5, read_timeout=60)


class BedrockServiceError(Exception):
    """Raised when the Bedrock Converse API call fails or returns unexpected data."""


class BedrockService:
    """Thin async wrapper around the boto3 bedrock-runtime converse API."""

    def __init__(self, region: str, model_id: str, client=None) -> None:
        self._model_id = model_id
        self._client = client or boto3.client(
            "bedrock-runtime", region_name=region, config=_BEDROCK_CONFIG
        )

    async def invoke(self, system_prompt: str, messages: list[dict]) -> str:
        """Invoke the configured Claude model and return the response text.

        Args:
            system_prompt: Instructions that shape the model's behaviour.
            messages: Conversation history as a list of dicts with at least
                      ``role`` (``"user"`` or ``"assistant"``) and ``content``
                      (str) keys. Extra keys such as ``sources`` are ignored.

        Returns:
            The text of the model's response.

        Raises:
            BedrockServiceError: If the API call fails or the response is malformed.
        """
        bedrock_messages = [
            {"role": msg["role"], "content": [{"text": msg["content"]}]}
            for msg in messages
        ]

        try:
            response = await asyncio.to_thread(
                self._client.converse,
                modelId=self._model_id,
                system=[{"text": system_prompt}],
                messages=bedrock_messages,
            )
        except ClientError as exc:
            raise BedrockServiceError(f"Bedrock API error: {exc}") from exc

        try:
            text = response["output"]["message"]["content"][0]["text"]
        except (KeyError, IndexError) as exc:
            raise BedrockServiceError(
                f"Unexpected Bedrock response format: {exc}"
            ) from exc

        if not text:
            raise BedrockServiceError("Bedrock returned an empty response")

        return text
