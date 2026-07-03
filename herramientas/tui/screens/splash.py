"""Pantalla de splash de bienvenida de MORGENSTERN."""

from __future__ import annotations

from textual.app import ComposeResult
from textual.containers import Vertical
from textual.screen import ModalScreen
from textual.widgets import LoadingIndicator, Static


class SplashScreen(ModalScreen[None]):
    """Pantalla de splash con logo ASCII al arrancar la TUI."""

    DEFAULT_CSS = """
    SplashScreen {
        align: center middle;
        background: $surface-darken-1;
    }
    #splash-box {
        width: 64;
        height: auto;
        border: thick $accent 60%;
        background: $surface;
        padding: 1 2;
        text-align: center;
    }
    #splash-logo {
        color: $accent;
        text-style: bold;
    }
    #splash-sub {
        color: $text-muted;
        margin: 1 0;
    }
    LoadingIndicator {
        height: 1;
        color: $accent;
    }
    """

    AUTO_FOCUS = None

    def compose(self) -> ComposeResult:
        with Vertical(id="splash-box"):
            yield Static(
                "\n".join(
                    [
                        r"    __  ___  ___  ___  ___  ___  ___  _____ ___  ",
                        r"   /  \| _ \/ __|| _ \| _ \| __|| _ \|_   _/ __| ",
                        r"  | () |   / (_ ||   /|  _/| _| |   /  | || (_ | ",
                        r"   \__/|_|_\\___||_|_\|_|  |___||_|_\  |_| \___| ",
                        r"                                                 ",
                    ]
                ),
                id="splash-logo",
            )
            yield Static("Factoría literaria automatizada · v13.0", id="splash-sub")
            yield LoadingIndicator()
            yield Static("[pulse]Pulsa cualquier tecla para continuar[/pulse]")

    def on_key(self) -> None:
        self.dismiss()

    def on_mount(self) -> None:
        self.set_timer(2.5, self.dismiss)
