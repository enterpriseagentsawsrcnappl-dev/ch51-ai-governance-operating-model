"""Model adapter for review drafts. It drafts a note that cites criteria; the gate decision stays with a person.

OfflineDrafter is deterministic and used for tests and the demo. BedrockDrafter calls Amazon Bedrock through the
Converse API when GOV_MODEL_PROVIDER=bedrock.
"""

from __future__ import annotations

from typing import Protocol

from app.config import Settings


class Drafter(Protocol):
    name: str

    def draft(self, gate_name: str, findings: list[str]) -> str: ...


class OfflineDrafter:
    name = "offline-drafter-v1"

    def draft(self, gate_name: str, findings: list[str]) -> str:
        return f"Review note for {gate_name}. " + " ".join(findings)


class BedrockDrafter:
    """Drafts with a Bedrock model. Needs AWS credentials; not used in tests."""

    name = "bedrock"

    def __init__(self, settings: Settings) -> None:
        import boto3

        self._client = boto3.client("bedrock-runtime", region_name=settings.aws_region)
        self._model_id = settings.bedrock_model_id

    def draft(self, gate_name: str, findings: list[str]) -> str:
        prompt = (f"Draft a short review note for the gate '{gate_name}'. Cite each criterion id in brackets. "
                  "Do not approve or reject.\n- " + "\n- ".join(findings))
        resp = self._client.converse(
            modelId=self._model_id,
            messages=[{"role": "user", "content": [{"text": prompt}]}],
            inferenceConfig={"maxTokens": 300, "temperature": 0},
        )
        return resp["output"]["message"]["content"][0]["text"].strip()


def build_drafter(settings: Settings) -> Drafter:
    return BedrockDrafter(settings) if settings.model_provider == "bedrock" else OfflineDrafter()
