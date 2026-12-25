import logging
import sqlite3

from datetime import datetime, timezone
from time import perf_counter

from pydantic import ValidationError

from app.tools.registry import get_tool
from app.database.enterprise_runtime import EnterpriseDatabaseError, database_provenance
from app.services.sap_connector_service import SAPConnectorError


logger = logging.getLogger(__name__)


def execute_tool(agent_id: str, tool_name: str, parameters: dict):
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
            (perf_counter() - started_at) * 1000, 3
        )
        return result

    # Validate tool existence, permissions and input parameters.
    tool = get_tool(tool_name)

    if tool is None:
        return finish("unknown_tool", "Requested tool is not registered.")

    if agent_id not in tool.allowed_agents:
        return finish(
            "forbidden",
            "Agent is not authorized to execute this tool.",
        )

    try:
        validated = tool.parameters.model_validate(parameters)
    except ValidationError:
        return finish(
            "invalid_parameters", "Tool parameters failed validation."
        )

    validated_parameters = validated.model_dump()
    result["parameters"] = validated_parameters

    # Execute only the predefined, read-only business operation.
    try:
        data = tool.handler(**validated_parameters)
        local_provenance = (
            database_provenance() if tool.source_system != "sap_sandbox" else {}
        )
    except SAPConnectorError:
        logger.warning("SAP sandbox operation failed: %s", tool_name)
        return finish("unavailable", "SAP sandbox operation failed.")
    except EnterpriseDatabaseError:
        logger.warning("Enterprise PostgreSQL lookup failed: %s", tool_name)
        return finish("unavailable", "Enterprise database operation failed.")
    except sqlite3.Error:
        logger.exception("Enterprise database operation failed: %s", tool_name)
        return finish("unavailable", "Enterprise database operation failed.")
    except Exception:
        # Do not log exception contents from an external provider.
        if tool.source_system == "sap_sandbox":
            logger.error("Unexpected SAP tool execution failure: %s", tool_name)
        else:
            logger.exception("Unexpected tool execution failure: %s", tool_name)
        return finish("execution_error", "Business tool execution failed.")

    retrieved_at = datetime.now(timezone.utc).isoformat()

    if tool.source_system == "sap_sandbox":
        result["provenance"] = {
            "source_type": "business_object",
            "source": "SAP Business Accelerator Hub",
            "source_system": "sap_sandbox",
            "environment": "sandbox",
            "protocol": "OData V2",
            "api": "API_BUSINESS_PARTNER",
            "entity": "A_BusinessPartner",
            "database": None,
            "synthetic": True,
            "tables": [],
            "lookup_parameters": validated_parameters,
            "retrieved_at": retrieved_at,
        }
    else:
        result["provenance"] = {
            "source_type": "business_object",
            "source": "NovaTech Enterprise Database",
            **local_provenance,
            "synthetic": True,
            "tables": list(tool.source_tables),
            "lookup_parameters": validated_parameters,
            "retrieved_at": retrieved_at,
        }

    if data is None or data == []:
        return finish("not_found", "No matching business records were found.")

    result["data"] = data
    return finish("success")
