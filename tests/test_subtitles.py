"""Tests para la generación de subtítulos SRT."""

from __future__ import annotations

from herramientas.subtitles import DEFAULT_WORDS_PER_MINUTE, _formatear_tiempo, texto_a_srt


class TestFormatearTiempo:
    def test_cero(self) -> None:
        assert _formatear_tiempo(0) == "00:00:00,000"

    def test_horas_minutos_segundos_y_ms(self) -> None:
        assert _formatear_tiempo(3661.123) == "01:01:01,123"

    def test_milisegundos_redondeo(self) -> None:
        assert _formatear_tiempo(0.9995) == "00:00:00,999"


class TestTextoASrt:
    def test_texto_vacio(self) -> None:
        assert texto_a_srt("") == ""

    def test_solo_espacios_y_saltos(self) -> None:
        assert texto_a_srt("   \n\n   ") == ""

    def test_un_parrafo(self) -> None:
        srt = texto_a_srt("Hola mundo")
        assert "1\n" in srt
        assert "Hola mundo" in srt

    def test_dos_parrafos(self) -> None:
        srt = texto_a_srt("Primer párrafo.\n\nSegundo párrafo.")
        bloques = srt.strip().split("\n\n")
        assert len(bloques) == 2
        assert bloques[0].startswith("1")
        assert bloques[1].startswith("2")

    def test_duracion_total_explicita(self) -> None:
        srt = texto_a_srt("Uno dos tres", duracion_total=60)
        assert "00:01:00,000" in srt

    def test_duracion_total_cero_usa_estimacion(self) -> None:
        # 4 palabras a WPM default => 1.6 s; duracion_total=0 debe ignorarse.
        srt = texto_a_srt("Uno dos tres cuatro", duracion_total=0)
        assert srt != ""
        assert "-->" in srt

    def test_palabras_por_minuto_custom(self) -> None:
        # 2 palabras a 60 WPM => 2 s.
        srt = texto_a_srt("Hola mundo", palabras_por_minuto=60)
        assert "00:00:02,000" in srt

    def test_default_words_per_minuto(self) -> None:
        assert DEFAULT_WORDS_PER_MINUTE == 150.0
