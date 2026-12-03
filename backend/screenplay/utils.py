import json


def parse_ai_json(response):

    if not isinstance(response, str):

        raise ValueError("AI response must be text.")

    response = response.strip()

    if response.startswith("```"):

        lines = response.splitlines()

        lines = lines[1:]

        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]

        response = "\n".join(lines).strip()

    try:

        result = json.loads(response)

    except json.JSONDecodeError as error:

        raise ValueError(
            f"AI returned invalid JSON: {error}"
        ) from error

    if not isinstance(result, dict):

        raise ValueError(
            "Expected a JSON object from the AI."
        )

    return result


def validate_required_fields(data, fields):

    if not isinstance(data, dict):

        raise ValueError("Expected an object.")

    for field in fields:

        if field not in data:

            raise ValueError(
                f"Missing required AI field: {field}"
            )

        value = data[field]

        if value is None:

            raise ValueError(
                f"Empty required AI field: {field}"
            )

        if isinstance(value, str) and not value.strip():

            raise ValueError(
                f"Empty required AI field: {field}"
            )

        if isinstance(value, (list, dict)) and not value:

            raise ValueError(
                f"Empty required AI field: {field}"
            )

    return data


def require_text(data, field):

    value = data.get(field)

    if not isinstance(value, str) or not value.strip():

        raise ValueError(
            f"{field} must be non-empty text."
        )

    return value.strip()