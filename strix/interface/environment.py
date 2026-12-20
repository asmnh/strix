"""Startup environment validation and Docker image management."""

import logging
import shutil
import sys

from rich.console import Console
from rich.panel import Panel
from rich.text import Text

from strix.config import IntegrationSettings, codex, inference, load_settings
from strix.interface.utils import check_docker_connection
from strix.runtime.local_image import local_image_id


logger = logging.getLogger(__name__)


def _missing_web_search_vars(integrations: IntegrationSettings) -> list[str]:
    """Mirror the web_search provider rules: which key(s) the selected provider needs."""
    if integrations.web_search_provider == "exa":
        return [] if integrations.exa_api_key else ["EXA_API_KEY"]
    if integrations.web_search_provider == "perplexity":
        return [] if integrations.perplexity_api_key else ["PERPLEXITY_API_KEY"]
    if integrations.exa_api_key or integrations.perplexity_api_key:
        return []
    return ["EXA_API_KEY", "PERPLEXITY_API_KEY"]


def validate_environment() -> None:
    logger.info("Validating environment")
    console = Console()
    missing_required_vars = []
    missing_optional_vars = []

    settings = load_settings()

    if codex.subscription_model(settings.llm.model):
        if not codex.is_authenticated():
            console.print(
                f"[red]STRIX_LLM={settings.llm.model} uses your ChatGPT subscription, "
                "but you're not signed in.[/] Provider login requires hosted permission. "
                "See [cyan]strix auth --help[/]."
            )
            sys.exit(1)
        logger.info("Environment OK (ChatGPT subscription)")
        return

    if not settings.llm.model:
        missing_required_vars.append("STRIX_LLM")

    if not settings.llm.api_key:
        missing_optional_vars.append("LLM_API_KEY")

    if not settings.llm.api_base:
        if inference.private():
            missing_required_vars.append("LLM_API_BASE")
        else:
            missing_optional_vars.append("LLM_API_BASE")

    missing_optional_vars.extend(_missing_web_search_vars(settings.integrations))

    if missing_required_vars:
        error_text = Text()
        error_text.append("MISSING REQUIRED ENVIRONMENT VARIABLES", style="bold red")
        error_text.append("\n\n", style="white")

        for var in missing_required_vars:
            error_text.append(f"• {var}", style="bold yellow")
            error_text.append(" is not set\n", style="white")

        if inference.private():
            error_text.append(
                "\nPrivate inference requires STRIX_LLM and an explicit private LLM_API_BASE. "
                "Check your local settings. A stored key cannot enable hosted inference.\n",
                style="white",
            )
        else:
            error_text.append(
                "\nHosted inference is permitted for this invocation. "
                "Check the selected model, destination and saved credentials.\n",
                style="white",
            )

        panel = Panel(
            error_text,
            title="[bold white]STRIX",
            title_align="left",
            border_style="red",
            padding=(1, 2),
        )

        logger.debug("Missing required env vars: %s", missing_required_vars)
        console.print("\n")
        console.print(panel)
        console.print()
        sys.exit(1)
    logger.info(
        "Environment OK (optional missing: %s)",
        missing_optional_vars or "none",
    )


def check_docker_installed() -> None:
    if shutil.which("docker") is None:
        logger.debug("Docker CLI not found in PATH")
        console = Console()
        error_text = Text()
        error_text.append("DOCKER NOT INSTALLED", style="bold red")
        error_text.append("\n\n", style="white")
        error_text.append("The 'docker' CLI was not found in your PATH.\n", style="white")
        error_text.append(
            "Please install Docker and ensure the 'docker' command is available.\n\n", style="white"
        )

        panel = Panel(
            error_text,
            title="[bold white]STRIX",
            title_align="left",
            border_style="red",
            padding=(1, 2),
        )
        console.print("\n", panel, "\n")
        sys.exit(1)
    logger.debug("Docker CLI present")


def require_local_image() -> None:
    from docker.errors import DockerException

    client = check_docker_connection()
    try:
        identifier = local_image_id(client, load_settings().runtime.image)
    except (ValueError, DockerException) as exc:
        panel = Panel(Text(str(exc)), title="SANDBOX IMAGE UNAVAILABLE", border_style="red")
        Console().print(panel)
        raise SystemExit(1) from exc
    finally:
        client.close()
    logger.debug("Local Docker image %s available", identifier)
