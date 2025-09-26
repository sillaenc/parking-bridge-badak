"""Scenario execution engine."""

from __future__ import annotations

import asyncio
import json
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, List, Sequence

from .command_builder import CommandBuilder, TransportType

if False:  # pragma: no cover - type checking helpers
    from badak_tool.transports.ble import BLETransport
    from badak_tool.transports.rs485 import RS485Transport


@dataclass(slots=True)
class ScenarioStep:
    """Single command execution step."""

    name: str
    transport: TransportType
    template: str | None = None
    manual_command: str | None = None
    expect_response: bool = True
    wait_seconds: float = 0.0

    @classmethod
    def from_dict(cls, data: dict) -> "ScenarioStep":
        return cls(
            name=data.get("name", "Unnamed Step"),
            transport=TransportType(data.get("transport", "rs485")),
            template=data.get("template"),
            manual_command=data.get("manual_command"),
            expect_response=data.get("expect_response", True),
            wait_seconds=float(data.get("wait_seconds", 0)),
        )

    def build_payload(self, builder: CommandBuilder) -> bytes:
        if self.manual_command:
            return builder.build_manual(self.manual_command)
        if self.template:
            return builder.build_from_template(self.template, self.transport)
        raise ValueError("템플릿 또는 수동 명령이 필요합니다.")


class ScenarioRunner:
    """Execute predefined automation scenarios."""

    def __init__(self, builder: CommandBuilder) -> None:
        self.builder = builder

    def load_json(self, path: Path) -> List[ScenarioStep]:
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            data = data.get("steps", [])
        return [ScenarioStep.from_dict(item) for item in data]

    def run_rs485(self, transport: "RS485Transport", steps: Sequence[ScenarioStep]) -> List[bytes]:
        responses: List[bytes] = []
        for step in steps:
            if step.transport is not TransportType.RS485:
                continue
            payload = step.build_payload(self.builder)
            transport.send(payload)
            response = transport.read() if step.expect_response else b""
            responses.append(response)
            if step.wait_seconds:
                time.sleep(step.wait_seconds)
        return responses

    async def run_ble(self, transport: "BLETransport", steps: Iterable[ScenarioStep]) -> List[bytes]:
        responses: List[bytes] = []
        for step in steps:
            if step.transport is not TransportType.BLE:
                continue
            payload = step.build_payload(self.builder)
            await transport.send(payload)
            if step.expect_response:
                try:
                    responses.append(await transport.read())
                except Exception:  # pragma: no cover - propagate but continue
                    responses.append(b"")
            else:
                responses.append(b"")
            if step.wait_seconds:
                await asyncio.sleep(step.wait_seconds)
        return responses
