"""Autocompletado fuzzy de comandos slash para el CLI de MORGENSTERN."""

from __future__ import annotations

from collections.abc import Iterator

from prompt_toolkit.completion import CompleteEvent, Completer, Completion
from prompt_toolkit.document import Document
from prompt_toolkit.formatted_text import HTML
from prompt_toolkit.styles import Style
from rich.markup import escape

from herramientas.cli_app.commands.base import Command
from herramientas.cli_app.session import MorgenSession
from herramientas.cli_app.theme import theme

STYLE = Style.from_dict(
    {
        "prompt": f"bold {theme('accent_blue')}",
        "completion-menu": f"bg:{theme('bg_panel')} fg:{theme('fg_primary')}",
        "completion-menu.completion": f"bg:{theme('bg_panel')} fg:{theme('fg_primary')}",
        "completion-menu.completion.current": (
            f"bg:{theme('bg_selected')} fg:{theme('fg_primary')} bold"
        ),
        "completion-menu.meta.completion": f"fg:{theme('fg_secondary')}",
        "completion-menu.meta.completion.current": f"fg:{theme('fg_secondary')}",
        "scrollbar": f"fg:{theme('fg_dim')} bg:{theme('bg_base')}",
    }
)


class SlashCommandCompleter(Completer):
    """Autocompletado fuzzy para comandos slash y sus argumentos."""

    def __init__(self, commands: dict[str, Command], session: MorgenSession | None = None) -> None:
        self.commands = commands
        self.session = session

    def get_completions(
        self, document: Document, complete_event: CompleteEvent
    ) -> Iterator[Completion]:
        text = document.text_before_cursor
        if not text.startswith("/"):
            return

        raw = text[1:]
        ending_space = raw.endswith(" ")
        tokens = raw.split()

        if not tokens or (len(tokens) == 1 and not ending_space):
            yield from self._complete_commands(tokens[0].lower() if tokens else "")
            return

        name = tokens[0].lower()
        cmd = self.commands.get(name)
        if cmd is None or cmd.arg_choices is None:
            return

        if ending_space:
            arg_index = len(tokens) - 1
            prefix = ""
            start_position = 0
        else:
            arg_index = len(tokens) - 2
            prefix = tokens[-1].lower()
            start_position = -len(tokens[-1])
        choices = cmd.arg_choices.get(arg_index, [])

        for choice in choices:
            if prefix and not choice.lower().startswith(prefix):
                continue
            yield Completion(
                choice,
                start_position=start_position,
                display=HTML(
                    f'<span style="fg:{theme("accent_blue")} bold">{escape(choice)}</span>'
                ),
                display_meta=HTML(
                    f'<span style="fg:{theme("fg_secondary")}">argumento</span>'
                ),
            )

    def _complete_commands(self, query: str) -> Iterator[Completion]:
        for name, cmd in self.commands.items():
            desc = getattr(cmd, "description", str(cmd))
            requires = getattr(cmd, "requires", "none")

            is_available = True
            reason = ""
            if self.session is not None:
                if requires == "proyecto":
                    if not self.session.active_project:
                        is_available = False
                        reason = " (requiere proyecto)"
                elif requires == "capitulo":
                    nodo = self.session.active_node
                    if (
                        nodo is None
                        or getattr(nodo, "proyecto", None) is None
                        or getattr(nodo, "arco", None) is None
                        or getattr(nodo, "capitulo", None) is None
                    ):
                        is_available = False
                        reason = " (requiere capítulo)"

            if not query or query in name.lower() or any(
                q in desc.lower() for q in query.split()
            ):
                if is_available:
                    display_meta = HTML(
                        f'<span style="fg:{theme("accent_green")}">●</span> '
                        f'<span style="fg:{theme("fg_secondary")}">{escape(desc)}</span>'
                    )
                else:
                    display_meta = HTML(
                        f'<span style="fg:{theme("accent_red")}">🔒 {escape(desc)}'
                        f'{escape(reason)}</span>'
                    )

                yield Completion(
                    f"/{name}",
                    start_position=-(len(query) + 1),
                    display=HTML(
                        f'<span style="fg:{theme("accent_blue")} bold">/{name}</span>'
                    ),
                    display_meta=display_meta,
                )
