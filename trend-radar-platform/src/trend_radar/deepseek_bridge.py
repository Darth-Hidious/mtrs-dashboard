from __future__ import annotations

import asyncio
import json
import os
import shutil
import subprocess
import tempfile
from datetime import datetime, timezone
from pathlib import Path

import yaml

from .models import AgentRun, SignalRecord
from .openrouter import EphemeralCredentialVault, LlmNotConfigured
from .provenance import ProvLedger


class DeepSeekHarnessBridge:
    """Optional one-shot DeepSeek Harness sidecar using the headless profile.

    This bridge is for analysis of supplied artefacts. The controlled source collector remains
    the only supported collection path in this platform.
    """

    def __init__(self, vault: EphemeralCredentialVault, ledger: ProvLedger, config: dict):
        self.vault = vault
        self.ledger = ledger
        self.package = config.get("package", "@deepseek-ai/dsh@0.1.0-rc.7")
        self.permission_mode = config.get("permission_mode", "read-only")
        self.timeout = int(config.get("timeout_seconds", 240))

    def available(self) -> bool:
        if shutil.which("npx") is None or shutil.which("node") is None:
            return False
        try:
            value = subprocess.run(
                ["node", "--version"], capture_output=True, text=True, timeout=5, check=True
            ).stdout.strip().lstrip("v")
            major, minor, *_ = [int(part) for part in value.split(".")]
            return major >= 24 or (major == 22 and minor >= 19)
        except Exception:
            return False

    def diagnostic(self) -> str:
        if shutil.which("npx") is None or shutil.which("node") is None:
            return "Node.js/npx not found"
        try:
            version = subprocess.run(
                ["node", "--version"], capture_output=True, text=True, timeout=5, check=True
            ).stdout.strip()
        except Exception:
            return "Unable to read Node.js version"
        return f"{version}; DeepSeek Harness requires Node ^22.19.0 or >=24"

    @staticmethod
    def prepare_workspace(workspace: Path, signals: list[SignalRecord], provenance_jsonld: str) -> None:
        workspace.mkdir(parents=True, exist_ok=True)
        (workspace / "signals.json").write_text(
            json.dumps([item.model_dump(mode="json") for item in signals], indent=2, default=str)
        )
        (workspace / "provenance.jsonld").write_text(provenance_jsonld)
        (workspace / "RESEARCH_POLICY.md").write_text(
            "# Research boundary\n\n"
            "Use only supplied artefacts and registered public sources. Do not bypass login, "
            "paywall, CAPTCHA, robots.txt, access controls or anti-bot measures. Preserve citations "
            "and distinguish observed evidence from inference.\n"
        )

    async def run(self, task: str, workspace: Path) -> AgentRun:
        run = AgentRun(agent_plugin="agent.deepseek-harness", task=task, status="running")
        started = datetime.now(timezone.utc)
        if not self.available():
            run.status = "unavailable"
            run.stderr = self.diagnostic()
            run.ended_at = datetime.now(timezone.utc)
            return run
        try:
            api_key, model, base_url = self.vault.secret()
        except LlmNotConfigured as exc:
            run.status = "failed"
            run.stderr = str(exc)
            run.ended_at = datetime.now(timezone.utc)
            return run
        run.model = model
        workspace.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="mtr-dsh-") as temporary:
            home = Path(temporary)
            settings = {
                "llm-pi-ai": {
                    "providers": {
                        "openrouter": {
                            "displayName": "OpenRouter",
                            "apiKeyEnv": "OPENROUTER_API_KEY",
                            "api": "openai-completions",
                            "baseURL": base_url,
                            "compat": {"thinkingFormat": "openrouter"},
                            "models": [
                                {
                                    "id": model,
                                    "name": model,
                                    "contextWindow": 131072,
                                    "maxTokens": 8192,
                                    "input": ["text"],
                                }
                            ],
                        }
                    }
                },
                "agent-default-model": {"provider": "openrouter", "model": model},
            }
            (home / "settings.yaml").write_text(yaml.safe_dump(settings, sort_keys=False))
            env = os.environ.copy()
            env.update(
                {
                    "DSH_HOME": str(home),
                    "DSH_PERMISSION_MODE": self.permission_mode,
                    "DSH_TELEMETRY_DISABLED": "1",
                    "OPENROUTER_API_KEY": api_key,
                }
            )
            constrained_task = (
                "You are operating inside a regional research trend-intelligence project. "
                "Analyse only files in the current workspace. Do not collect new data or bypass "
                "login, paywall, CAPTCHA, robots.txt, access controls or anti-bot systems. Preserve "
                "source identifiers and distinguish observations from inference.\n\nTASK:\n" + task
            )
            process = await asyncio.create_subprocess_exec(
                "npx",
                "--yes",
                self.package,
                "--profile",
                "headless",
                constrained_task,
                cwd=str(workspace),
                env=env,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            try:
                stdout, stderr = await asyncio.wait_for(process.communicate(), timeout=self.timeout)
            except asyncio.TimeoutError:
                process.kill()
                await process.wait()
                run.status = "failed"
                run.stderr = f"DeepSeek Harness exceeded the {self.timeout}s timeout"
            else:
                run.stdout = stdout.decode(errors="replace")[-100_000:]
                run.stderr = stderr.decode(errors="replace")[-20_000:]
                run.status = "completed" if process.returncode == 0 else "failed"
        run.ended_at = datetime.now(timezone.utc)
        model_agent = self.ledger.agent(
            f"urn:mtr:agent:model:openrouter:{model.replace('/', '-')}",
            "software",
            {"model": model, "provider": "openrouter"},
        )
        activity = self.ledger.activity(
            "DeepSeekHarnessRun",
            {
                "runId": run.id,
                "status": run.status,
                "package": self.package,
                "permissionMode": self.permission_mode,
                "telemetryDisabled": True,
            },
            started=started,
            ended=run.ended_at,
        )
        self.ledger.associated(activity, model_agent)
        entity = self.ledger.entity(
            "AgentOutput",
            {"stdout": run.stdout, "stderr": run.stderr, "status": run.status},
            {"runId": run.id, "status": run.status},
        )
        self.ledger.generated(entity, activity)
        self.ledger.attributed(entity, model_agent)
        run.prov_uri = str(entity)
        self.ledger.save()
        return run
