from pathlib import Path

import pytest

from herramientas.api_client import RespuestaLLM
from herramientas.orquestador import MotorMorgenstern


def test_hash_archivos_es_estable(tmp_path):
    archivo = tmp_path / "test.md"
    archivo.write_text("contenido", encoding="utf-8")

    motor = MotorMorgenstern(num_workers=1, proveedor_llm="mock")
    h1 = motor._hash_archivos([archivo])
    h2 = motor._hash_archivos([archivo])
    assert h1 == h2
    assert isinstance(h1, str)


def test_registro_costes_es_por_instancia():
    motor_a = MotorMorgenstern(num_workers=1, proveedor_llm="mock")
    motor_b = MotorMorgenstern(num_workers=1, proveedor_llm="mock")

    motor_a.registrar_gasto("proyecto_x", 1000, 500)
    assert "proyecto_x" in motor_a.registro_costes
    assert "proyecto_x" not in motor_b.registro_costes


def _crear_estructura_minima(proyecto: Path):
    """Crea la nueva estructura de proyecto mínima para tests."""
    (proyecto / "mundo" / "setting").mkdir(parents=True)
    (proyecto / "mundo" / "sistemas").mkdir(parents=True)
    (proyecto / "mundo" / "geografia" / "mapa").mkdir(parents=True)
    (proyecto / "tension").mkdir(parents=True)
    (proyecto / "linea_temporal").mkdir(parents=True)
    (proyecto / "personajes").mkdir(parents=True)
    (proyecto / "arcos" / "001_arco" / "capitulos" / "001_cap").mkdir(parents=True)

    (proyecto / "config_proyecto.md").write_text("# Config\n\nGenero: fantasia", encoding="utf-8")
    (proyecto / "mundo" / "setting" / "genero.md").write_text("fantasia", encoding="utf-8")
    (proyecto / "mundo" / "setting" / "tono.md").write_text("oscuro", encoding="utf-8")
    (proyecto / "mundo" / "setting" / "reglas_del_mundo.md").write_text("reglas", encoding="utf-8")
    (proyecto / "mundo" / "setting" / "tecnologia_o_magia.md").write_text("magia", encoding="utf-8")
    (proyecto / "mundo" / "sistemas" / "magia_dura.md").write_text("Magia", encoding="utf-8")
    (proyecto / "mundo" / "geografia" / "facciones.md").write_text("Facciones", encoding="utf-8")
    regiones = proyecto / "mundo" / "geografia" / "mapa" / "regiones.md"
    regiones.write_text("Regiones", encoding="utf-8")
    (proyecto / "tension" / "curva_maestra.md").write_text("Tensión", encoding="utf-8")
    (proyecto / "linea_temporal" / "cronologia.md").write_text("Crono", encoding="utf-8")

    ruta_cap = proyecto / "arcos" / "001_arco" / "capitulos" / "001_cap"
    (ruta_cap / "borrador.md").write_text("# Borrador\n\nTexto en bruto.", encoding="utf-8")
    (ruta_cap / "resumen_capitulo.md").write_text("# Resumen\n\n", encoding="utf-8")
    (ruta_cap / "cambios_cliente.txt").write_text("", encoding="utf-8")

    ruta_arco = proyecto / "arcos" / "001_arco"
    (ruta_arco / "resumen_arco.md").write_text("# Arco\n\n", encoding="utf-8")
    (ruta_arco / "curva_tension.md").write_text("# Tensión\n\n", encoding="utf-8")
    (ruta_arco / "objetivos.md").write_text("# Objetivos\n\n", encoding="utf-8")


def test_filtrar_personajes_detecta_nombre_en_borrador(tmp_path):
    proyecto = tmp_path / "proyectos" / "test"
    personaje_dir = proyecto / "personajes" / "001_protagonista"
    personaje_dir.mkdir(parents=True)
    (personaje_dir / "ficha.md").write_text("contexto", encoding="utf-8")
    (personaje_dir / "evolucion.md").write_text("evolucion", encoding="utf-8")
    (personaje_dir / "relaciones.md").write_text("relaciones", encoding="utf-8")

    from herramientas import orquestador as orq_mod

    old_root = orq_mod.ROOT_DIR
    try:
        orq_mod.ROOT_DIR = tmp_path
        motor = MotorMorgenstern(num_workers=1, proveedor_llm="mock")
        rutas = motor._filtrar_personajes("test", "El protagonista caminaba.")
        assert len(rutas) == 3
        assert any("001_protagonista" in str(r) for r in rutas)
    finally:
        orq_mod.ROOT_DIR = old_root


def test_filtrar_personajes_no_coincide_parcialmente(tmp_path):
    """Nombres cortos como 'al' no deben coincidir con la preposición 'al'."""
    proyecto = tmp_path / "proyectos" / "test"
    personaje_dir = proyecto / "personajes" / "001_al"
    personaje_dir.mkdir(parents=True)
    (personaje_dir / "ficha.md").write_text("contexto", encoding="utf-8")

    from herramientas import orquestador as orq_mod

    old_root = orq_mod.ROOT_DIR
    try:
        orq_mod.ROOT_DIR = tmp_path
        motor = MotorMorgenstern(num_workers=1, proveedor_llm="mock")
        rutas = motor._filtrar_personajes("test", "Fui al mercado.")
        assert len(rutas) == 0
    finally:
        orq_mod.ROOT_DIR = old_root


def test_filtrar_personajes_con_aliases(tmp_path):
    """Debe detectar personajes usando aliases YAML, markdown o partes del nombre de la carpeta."""
    proyecto = tmp_path / "proyectos" / "test"

    # Personaje 1: Vlad (detectado por nombre de carpeta split)
    pj1_dir = proyecto / "personajes" / "001_lord_vlad"
    pj1_dir.mkdir(parents=True)
    (pj1_dir / "ficha.md").write_text(
        "# Vlad\n\n## IDENTIDAD\n- **Nombre completo:** Lord Vlad",
        encoding="utf-8",
    )
    (pj1_dir / "evolucion.md").write_text("evo", encoding="utf-8")
    (pj1_dir / "relaciones.md").write_text("rel", encoding="utf-8")

    # Personaje 2: Chloe (detectado por alias YAML frontmatter)
    pj2_dir = proyecto / "personajes" / "002_chloe_valencia"
    pj2_dir.mkdir(parents=True)
    (pj2_dir / "ficha.md").write_text(
        "---\naliases:\n  - chlo\n  - valen\n---\n# Chloe",
        encoding="utf-8",
    )
    (pj2_dir / "evolucion.md").write_text("evo", encoding="utf-8")
    (pj2_dir / "relaciones.md").write_text("rel", encoding="utf-8")

    # Personaje 3: Asha (detectado por alias Markdown bullet)
    pj3_dir = proyecto / "personajes" / "003_asha_ignis"
    pj3_dir.mkdir(parents=True)
    (pj3_dir / "ficha.md").write_text(
        "# Asha\n\n## IDENTIDAD\n- **Alias:** ceniza, fenix",
        encoding="utf-8",
    )
    (pj3_dir / "evolucion.md").write_text("evo", encoding="utf-8")
    (pj3_dir / "relaciones.md").write_text("rel", encoding="utf-8")

    from herramientas import orquestador as orq_mod

    old_root = orq_mod.ROOT_DIR
    try:
        orq_mod.ROOT_DIR = tmp_path
        motor = MotorMorgenstern(num_workers=1, proveedor_llm="mock")

        # Test 1: Buscar "Vlad" (debe coincidir con lord_vlad por split)
        rutas1 = motor._filtrar_personajes("test", "Vlad caminaba en silencio.")
        assert len(rutas1) == 3
        assert any("001_lord_vlad" in str(r) for r in rutas1)

        # Test 2: Buscar "chlo" (debe coincidir por alias YAML)
        rutas2 = motor._filtrar_personajes("test", "Aparece chlo en la taberna.")
        assert len(rutas2) == 3
        assert any("002_chloe_valencia" in str(r) for r in rutas2)

        # Test 3: Buscar "ceniza" (debe coincidir por alias Markdown)
        rutas3 = motor._filtrar_personajes("test", "El fuego y la ceniza cayeron.")
        assert len(rutas3) == 3
        assert any("003_asha_ignis" in str(r) for r in rutas3)
    finally:
        orq_mod.ROOT_DIR = old_root


@pytest.mark.asyncio
async def test_procesar_capitulo_con_mock(tmp_path, monkeypatch):
    from herramientas import orquestador as orq_mod

    proyecto = tmp_path / "proyectos" / "test"
    _crear_estructura_minima(proyecto)

    monkeypatch.setattr(orq_mod, "ROOT_DIR", tmp_path)
    monkeypatch.setattr(orq_mod, "CACHE_DIR", tmp_path / "cache")
    (tmp_path / "cache").mkdir(parents=True, exist_ok=True)

    motor = MotorMorgenstern(num_workers=1, proveedor_llm="mock")
    await motor._procesar_capitulo("test", "001_arco", "001_cap", "escritura", skip_auditoria=True)

    ruta_caps = proyecto / "arcos" / "001_arco" / "capitulos" / "001_cap"
    versiones = list(ruta_caps.glob("texto_v*.md"))
    assert len(versiones) == 1


@pytest.mark.asyncio
async def test_rechazo_formato_no_sobrescribe_texto(tmp_path, monkeypatch):
    from herramientas import orquestador as orq_mod

    monkeypatch.setattr(orq_mod, "ROOT_DIR", tmp_path)
    monkeypatch.setattr(orq_mod, "CACHE_DIR", tmp_path / "cache")
    (tmp_path / "cache").mkdir(parents=True, exist_ok=True)

    motor = MotorMorgenstern(num_workers=1, proveedor_llm="mock")

    async def mock_llamar(prompt, agente):
        if agente == "redactor":
            return RespuestaLLM("Texto del redactor", 10, 10, "mock")
        if agente == "auditor_narrativo":
            return RespuestaLLM("APROBADO", 5, 5, "mock")
        if agente == "auditor_formato":
            return RespuestaLLM("RECHAZADO: fallo tipográfico", 5, 5, "mock")
        raise ValueError(agente)

    monkeypatch.setattr(motor, "llamar_api_llm", mock_llamar)

    texto, logs_narr, log_fmt = await motor.procesar_ciclo_capitulo(
        "test", "001_arco", "001_cap", "ctx"
    )
    assert texto == "Texto del redactor"


def test_aprobado_formato_con_texto_limpio_aplica_correcciones():
    from herramientas.orquestador import MotorMorgenstern

    texto_redactor = "# Capítulo 1\n\nTexto original del redactor."
    texto_formato = "APROBADO\n\n# Capítulo 1\n\nTexto corregido y pulido por el auditor."
    resultado = MotorMorgenstern._aplicar_correcciones_formato(texto_redactor, texto_formato)
    assert "Texto corregido y pulido por el auditor" in resultado
    assert "APROBADO" not in resultado


def test_aprobado_formato_solo_veredicto_conserva_redactor():
    from herramientas.orquestador import MotorMorgenstern

    texto_redactor = "Capítulo completo del redactor."
    texto_formato = "APROBADO"
    resultado = MotorMorgenstern._aplicar_correcciones_formato(texto_redactor, texto_formato)
    assert resultado == texto_redactor


def test_aprobado_formato_con_reporte_largo_no_contamina():
    from herramientas.orquestador import MotorMorgenstern

    texto_redactor = "Capítulo completo del redactor."
    texto_formato = "APROBADO\n\n- Sin errores tipográficos\n- Sin muletillas"
    resultado = MotorMorgenstern._aplicar_correcciones_formato(texto_redactor, texto_formato)
    assert resultado == texto_redactor


def test_checkpoint_por_capitulo_sin_condicion_de_carrera(tmp_path):
    from herramientas import orquestador as orq_mod

    old_root = orq_mod.ROOT_DIR
    try:
        orq_mod.ROOT_DIR = tmp_path
        motor = MotorMorgenstern(num_workers=1, proveedor_llm="mock")
        motor._guardar_checkpoint("test", "001_arco", "001_cap", "COMPLETADO", 1)
        motor._guardar_checkpoint("test", "001_arco", "002_cap", "COMPLETADO", 2)

        ruta1 = motor._ruta_checkpoint("test", "001_arco", "001_cap")
        ruta2 = motor._ruta_checkpoint("test", "001_arco", "002_cap")
        assert ruta1.exists()
        assert ruta2.exists()
        assert ruta1 != ruta2
    finally:
        orq_mod.ROOT_DIR = old_root


def test_guardar_artefacto_limpia_resumen(tmp_path, monkeypatch):
    from herramientas import orquestador as orq_mod

    monkeypatch.setattr(orq_mod, "ROOT_DIR", tmp_path)

    motor = MotorMorgenstern(num_workers=1, proveedor_llm="mock")
    texto_con_resumen = "Texto de la novela\n\n<!-- RESUMEN_CAPITULO -->\n- **Resumen:** Algo pasó"

    artefacto = motor._guardar_artefacto(
        proyecto="test",
        arco="001_arco",
        capitulo="001_cap",
        texto=texto_con_resumen,
        contexto="ctx",
        logs_narrativos=[],
        log_formato=RespuestaLLM("APROBADO", 0, 0, "mock"),
    )

    # El archivo del resumen debe existir y tener el resumen
    resumen_file = (
        tmp_path
        / "proyectos"
        / "test"
        / "arcos"
        / "001_arco"
        / "capitulos"
        / "001_cap"
        / "resumen_capitulo.md"
    )
    assert resumen_file.exists()
    assert "Algo pasó" in resumen_file.read_text(encoding="utf-8")

    # El archivo de texto final no debe tener el bloque de resumen
    texto_salida = artefacto.ruta_texto.read_text(encoding="utf-8")
    assert "Texto de la novela" in texto_salida
    assert "<!-- RESUMEN_CAPITULO -->" not in texto_salida
    assert "Algo pasó" not in texto_salida
