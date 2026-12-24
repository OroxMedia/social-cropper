def main() -> None:
    """Load the desktop UI only when the application entry point is called."""
    from .app import main as run_app

    run_app()

__all__ = ["main"]
