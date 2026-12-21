
import logging
import sqlite3

from datetime import datetime, timezone
from time import perf_counter

from pydantic import ValidationError

from app.tools.registry import get_tool


logger = logging.getLogger(__name__)


def execute_tool(
    agent_id: str,
    tool_name: str,
    parameters: dict,
):
    started_at = perf_counter()

    result = {
        "agent_id": agent_id,
        "tool_name": tool_name,
        "status": None,
        "parameters": None,
        "data": None,
        "provenance": None,
        "error": None,
    }

    def finish(status, error=None):
        result["status"] = status
        result["error"] = error
        result["execution_time_ms"] = round(
            (perf_counter() - started_at) * 1000,
            3,
        )
        return result

    # 1. Validate tool existence

    tool = get_tool(tool_name)

    if tool is None:
        return finish(
            "unknown_tool",
            "Requested tool is not registered.",
        )

    # 2. Validate agent permissions

    if agent_id not in tool.allowed_agents:
        return finish(
            "forbidden",
            "Agent is not authorized to execute this tool.",
        )

    # 3. Validate input parameters

    try:
        validated = tool.parameters.model_validate(
            parameters
        )

    except ValidationError:
        return finish(
            "invalid_parameters",
            "Tool parameters failed validation.",
        )

    validated_parameters = validated.model_dump()

    result["parameters"] = validated_parameters

    # 4. Execute the predefined business operation

    try:
        data = tool.handler(**validated_parameters)

    except sqlite3.Error:
        logger.exception(
            "Enterprise database operation failed: %s",
            tool_name,
        )

        return finish(
            "unavailable",
            "Enterprise database operation failed.",
        )

    except Exception:
        logger.exception(
            "Unexpected tool execution failure: %s",
            tool_name,
        )

        return finish(
            "execution_error",
            "Business tool execution failed.",
        )

    # 5. Attach structured provenance

    result["provenance"] = {
        "source_type": "business_object",
        "source": "NovaTech Enterprise Database",
        "database": "enterprise.db",
        "synthetic": True,
        "tables": list(tool.source_tables),
        "lookup_parameters": validated_parameters,
        "retrieved_at": datetime.now(
            timezone.utc
        ).isoformat(),
    }

    # 6. Handle missing business records

    if data is None or data == []:
        return finish(
            "not_found",
            "No matching business records were found.",
        )

    # 7. Return successful structured evidence

    result["data"] = data

    return finish("success")
