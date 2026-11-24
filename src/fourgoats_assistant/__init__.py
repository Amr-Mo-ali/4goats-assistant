"""4goats assistant package. Importing it does not create clients or read configuration."""


def main() -> None:
    """Start the development server on loopback without automatic reload."""
    import uvicorn

    uvicorn.run("fourgoats_assistant.api:create_app", factory=True, host="127.0.0.1", port=8010)
