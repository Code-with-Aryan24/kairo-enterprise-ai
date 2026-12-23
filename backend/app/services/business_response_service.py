from decimal import Decimal


def format_currency(amount_paise: int) -> str:
    """Convert integer paise into an INR display value."""
    amount = Decimal(amount_paise) / Decimal(100)
    return f"\u20b9{amount:,.2f}"


def format_status(status: str) -> str:
    return status.replace("_", " ").lower()


def format_employee_profile(data: dict) -> str:
    return (
        f"{data['name']} ({data['employee_id']}) "
        f"is designated as {data['designation']} "
        f"in the {data['department']} department. "
        f"Employment status: {format_status(data['employment_status'])}."
    )


def format_leave_balance(data: list) -> str:
    first = data[0]
    lines = [
        f"Leave balances for {first['employee_name']} "
        f"({first['employee_id']}) in {first['year']}:"
    ]
    for record in data:
        leave_type = record["leave_type"].capitalize()
        lines.append(
            f"- {leave_type} leave: "
            f"{record['remaining_days']} days remaining "
            f"({record['used_days']} used out of "
            f"{record['allocated_days']} allocated)."
        )
    return "\n".join(lines)


def format_expense_claim(data: dict) -> str:
    return (
        f"Expense claim {data['claim_id']} "
        f"for {data['employee_name']} ({data['employee_id']}) is "
        f"{format_status(data['status'])}. "
        f"The claim amount is {format_currency(data['amount_paise'])} "
        f"under the {data['category']} category. "
        f"It was submitted on {data['submitted_at']}."
    )


def format_expense_summary(data: dict) -> str:
    lines = [
        f"Expense summary for {data['employee_name']} ({data['employee_id']}):",
        f"- Total claims: {data['total_claims']}",
        f"- Total claimed amount: {format_currency(data['total_amount_paise'])}",
    ]
    for record in data["status_breakdown"]:
        status = format_status(record["status"]).capitalize()
        lines.append(
            f"- {status}: {record['claim_count']} claim(s), "
            f"{format_currency(record['total_amount_paise'])}"
        )
    return "\n".join(lines)


def format_support_ticket(data: dict) -> str:
    return (
        f"Support ticket {data['ticket_id']} ({data['subject']}) is currently "
        f"{format_status(data['status'])}. "
        f"Priority: {format_status(data['priority'])}. "
        f"Reported by {data['employee_name']} ({data['employee_id']}) "
        f"on {data['created_at']}."
    )


def format_purchase_order(data: dict) -> str:
    return (
        f"Purchase order {data['order_id']} "
        f"is currently {format_status(data['status'])}. "
        f"The supplier is {data['supplier']}, "
        f"and the order belongs to the {data['department']} department. "
        f"Order value: {format_currency(data['amount_paise'])}. "
        f"Created on {data['created_at']}."
    )


def format_department_overview(data: list) -> str:
    total_employees = sum(record["employee_count"] for record in data)
    active_employees = sum(record["active_employees"] for record in data)
    lines = [
        "NovaTech department overview:",
        f"- Total departments: {len(data)}",
        f"- Total employees: {total_employees}",
        f"- Active employees: {active_employees}",
        "\nDepartment breakdown:",
    ]
    for record in data:
        lines.append(
            f"- {record['department']}: {record['employee_count']} employee(s), "
            f"{record['active_employees']} active."
        )
    return "\n".join(lines)


def format_sap_business_partner(data: dict) -> str:
    lines = [
        f"SAP business partner {data['business_partner_id']}:",
        f"- Name: {data.get('full_name') or 'Not available'}",
        f"- Category: {data.get('category') or 'Not available'}",
        f"- Grouping: {data.get('grouping') or 'Not available'}",
        f"- Supplier ID: {data.get('supplier_id') or 'Not available'}",
        f"- Customer ID: {data.get('customer_id') or 'Not available'}",
    ]
    return "\n".join(lines)


def format_sap_business_partner_list(data: list) -> str:
    lines = [f"Retrieved {len(data)} SAP business partners:"]
    for record in data:
        partner_id = record["business_partner_id"]
        name = record.get("full_name") or "Name not available"
        lines.append(f"- {partner_id}: {name}")
    return "\n".join(lines)


FORMATTERS = {
    "get_employee_profile": format_employee_profile,
    "get_leave_balance": format_leave_balance,
    "get_expense_claim": format_expense_claim,
    "get_employee_expense_summary": format_expense_summary,
    "get_support_ticket": format_support_ticket,
    "get_purchase_order": format_purchase_order,
    "get_department_overview": format_department_overview,
    "get_sap_business_partner": format_sap_business_partner,
    "list_sap_business_partners": format_sap_business_partner_list,
}


def format_tool_result(result: dict) -> str:
    tool_name = result["tool_name"]
    status = result["status"]
    parameters = result.get("parameters") or {}
    lookup = ", ".join(f"{key}: {value}" for key, value in parameters.items())
    lookup = lookup or "requested operation"

    if status == "not_found":
        return f"No matching business records were found for {lookup}."

    if status == "unavailable":
        source_label = (
            "SAP sandbox"
            if tool_name in (
                "get_sap_business_partner", "list_sap_business_partners"
            )
            else "enterprise database"
        )
        return (
            f"The {source_label} is currently unavailable for {lookup}. "
            "Please try again later."
        )

    if status == "forbidden":
        return (
            "The selected agent is not authorized "
            "to perform this business operation."
        )

    if status == "invalid_parameters":
        return (
            "The supplied business lookup parameters are invalid. "
            "Please check the identifier and try again."
        )

    if status != "success":
        return "KAIRO could not complete the requested business operation."

    formatter = FORMATTERS.get(tool_name)
    if formatter is None:
        raise ValueError(f"No response formatter registered for {tool_name}")

    return formatter(result["data"])


def build_business_response(tool_results: list[dict]) -> dict:
    sections = []
    business_sources = []

    for result in tool_results:
        sections.append(format_tool_result(result))
        if result["status"] == "success":
            business_sources.append({
                "tool_name": result["tool_name"],
                "agent_id": result["agent_id"],
                "parameters": result["parameters"],
                "provenance": result["provenance"],
                "data": result["data"],
            })

    answer = "\n\n".join(sections)
    source_labels = []

    for source in business_sources:
        provenance = source.get("provenance") or {}
        if provenance.get("source_system") == "sap_sandbox":
            label = "SAP Business Accelerator Hub (sandbox demonstration data)"
        else:
            label = "NovaTech Enterprise Database (synthetic demonstration data)"
        if label not in source_labels:
            source_labels.append(label)

    if source_labels:
        answer += "\n\nSource: " + "; ".join(source_labels) + "."

    return {
        "answer": answer,
        "business_sources": business_sources,
        "successful_tools": len(business_sources),
        "failed_tools": len(tool_results) - len(business_sources),
    }


def combine_enterprise_responses(
    business_response: dict,
    document_response: dict | None = None,
) -> dict:
    answer = business_response["answer"]
    sources = []

    if document_response is not None:
        answer = (
            "Business records:\n\n" + answer
            + "\n\nDocument knowledge:\n\n" + document_response["answer"]
        )
        sources = document_response.get("sources", [])

    return {
        "answer": answer,
        "sources": sources,
        "business_sources": business_response["business_sources"],
    }
