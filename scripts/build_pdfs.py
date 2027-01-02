"""Genera los tres PDF ficticios que usa el RAG, en data/docs/.

El contenido es original y ficticio, escrito para ser coherente con los equipos y las
magnitudes de la base de datos (codigos P-xxx, M-xxx, C-xxx, V-xxx, T-xxx).

Uso: python scripts/build_pdfs.py
"""

from __future__ import annotations

from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

OUT = Path(__file__).resolve().parents[1] / "data" / "docs"
DISCLAIMER = "Documento ficticio elaborado con fines académicos. No debe usarse en una instalación real."

styles = getSampleStyleSheet()
H1 = ParagraphStyle("H1", parent=styles["Heading1"], fontSize=16, spaceAfter=10)
BODY = ParagraphStyle("BODY", parent=styles["BodyText"], fontSize=10.5, leading=15, spaceAfter=6)
BULLET = ParagraphStyle("BULLET", parent=BODY, leftIndent=14, bulletIndent=4, spaceAfter=3)
TITLE = ParagraphStyle("TITLE", parent=styles["Title"], fontSize=22, spaceAfter=18)
SUB = ParagraphStyle("SUB", parent=styles["BodyText"], fontSize=11, alignment=1, textColor=colors.grey)


def table(rows):
    """Cada columna mide lo que su texto mas largo: si se tocan, el lector de PDF pega las celdas ("sensor24 horas")."""
    size = 9.5
    while True:
        widths = [max(stringWidth(str(c), "Helvetica", size) for c in col) + 16 for col in zip(*rows)]
        if sum(widths) <= A4[0] - 4 * cm:
            break
        size -= 0.5
    t = Table(rows, colWidths=widths, repeatRows=1)
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#E8EEF4")),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#9AA5B1")),
        ("FONTSIZE", (0, 0), (-1, -1), size),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
    ]))
    return t


def P(text):
    return Paragraph(text, BODY)


def B(items):
    return [Paragraph(i, BULLET, bulletText="•") for i in items]


def build(filename: str, code: str, title: str, subtitle: str, sections: list[tuple[str, list]]):
    def footer(canvas, doc):
        canvas.saveState()
        canvas.setFont("Helvetica", 8)
        canvas.setFillColor(colors.grey)
        canvas.drawString(2 * cm, 1.2 * cm, f"{code} | {DISCLAIMER}")
        canvas.drawRightString(A4[0] - 2 * cm, 1.2 * cm, f"Página {doc.page}")
        canvas.restoreState()

    story: list = [Spacer(1, 5 * cm), Paragraph(title, TITLE), Paragraph(subtitle, SUB), Spacer(1, 1 * cm),
                   Paragraph(f"Código del documento: {code}", SUB), Paragraph("Versión 1.0 - Octubre de 2026", SUB),
                   Spacer(1, 1 * cm), Paragraph(DISCLAIMER, SUB)]
    for heading, content in sections:
        story.append(PageBreak())
        story.append(Paragraph(heading, H1))
        story.extend(content)
    doc = SimpleDocTemplate(str(OUT / filename), pagesize=A4, leftMargin=2 * cm, rightMargin=2 * cm,
                            topMargin=2 * cm, bottomMargin=2 * cm, title=title, author="Planta ficticia")
    doc.build(story, onFirstPage=footer, onLaterPages=footer)


def manual_mantenimiento():
    sections = [
        ("1. Objetivo y alcance", [
            P("Este manual define las tareas y las frecuencias de mantenimiento preventivo de los equipos "
              "rotativos y eléctricos de la planta: bombas (códigos P-101 a P-110), motores (M-301 a M-310), "
              "compresores (C-201 a C-208), ventiladores (V-401 a V-406) y transformadores (T-501 a T-506)."),
            P("Las frecuencias indicadas son las de referencia para un equipo en servicio normal. Un equipo de "
              "criticidad alta se inspecciona con la frecuencia indicada o con la mitad del intervalo, lo que "
              "resulte más exigente. Los equipos de criticidad baja pueden extender el intervalo hasta un 25%, "
              "con aprobación del supervisor."),
            P("Toda tarea preventiva se registra como una orden de mantenimiento de tipo preventivo, con las horas "
              "trabajadas y los repuestos utilizados."),
        ]),
        ("2. Bombas centrífugas", [
            P("Aplica a P-101 a P-110."),
            table([
                ["Tarea", "Frecuencia"],
                ["Inspección visual de fugas en el sello mecánico", "Mensual"],
                ["Lubricación de rodamientos con grasa NLGI 2", "Cada 3 meses"],
                ["Verificación de alineación bomba-motor", "Cada 6 meses"],
                ["Revisión del sello mecánico y cambio si hay desgaste", "Anual"],
                ["Limpieza de filtros de succión", "Cada 2 meses"],
            ]),
            Spacer(1, 8),
            P("Si se detecta una fuga continua en el sello, la bomba pasa a estado en mantenimiento y se abre "
              "una orden correctiva de prioridad media. La alineación fuera de tolerancia es la causa más "
              "frecuente de vibración elevada en bombas."),
        ]),
        ("3. Motores eléctricos", [
            P("Aplica a M-301 a M-310."),
            table([
                ["Tarea", "Frecuencia"],
                ["Lubricación de rodamientos con grasa de base litio", "Cada 2.500 horas de funcionamiento o cada 4 meses, lo que ocurra primero"],
                ["Limpieza de aletas de refrigeración y rejillas", "Cada 3 meses"],
                ["Medición de resistencia de aislación del bobinado", "Anual"],
                ["Revisión de bornes y conexiones", "Cada 6 meses"],
                ["Medición de corriente y comparación con la placa", "Mensual"],
            ]),
            Spacer(1, 8),
            P("Un motor que opera de forma sostenida por encima de su corriente nominal debe revisarse por "
              "sobrecarga mecánica o desbalance de tensión antes de volver a su régimen normal."),
        ]),
        ("4. Compresores de tornillo", [
            P("Aplica a C-201 a C-208."),
            table([
                ["Tarea", "Frecuencia"],
                ["Cambio del filtro de aire de admisión", "Cada 1.000 horas de funcionamiento"],
                ["Cambio de aceite y del filtro de aceite", "Cada 4.000 horas de funcionamiento"],
                ["Revisión del separador de aceite", "Cada 8.000 horas de funcionamiento"],
                ["Prueba de la válvula de seguridad", "Anual"],
                ["Drenaje de condensados del tanque", "Semanal"],
            ]),
            Spacer(1, 8),
            P("La presión normal de trabajo de los compresores está por debajo de 8,5 bar. Una presión sostenida "
              "por encima de ese valor indica una posible falla del control de carga o filtros saturados."),
        ]),
        ("5. Ventiladores y transformadores", [
            P("Ventiladores axiales (V-401 a V-406):"),
            *B(["Balanceo del rotor: una vez por año o cuando la vibración supere el umbral de alerta.",
                "Tensión y estado de las correas: cada 3 meses.",
                "Limpieza de álabes: cada 6 meses."]),
            P("Transformadores de distribución (T-501 a T-506):"),
            *B(["Inspección termográfica de bornes y conexiones: cada 6 meses.",
                "Ajuste de bornes con torque especificado: una vez por año.",
                "Análisis de aceite dieléctrico: una vez por año.",
                "Verificación del nivel de aceite y de las silicagel: cada 3 meses."]),
        ]),
    ]
    build("manual_mantenimiento_preventivo.pdf", "MAN-001", "Manual de Mantenimiento Preventivo",
          "Equipos rotativos y eléctricos de la planta", sections)


def procedimiento_alarmas():
    sections = [
        ("1. Objetivo y niveles de severidad", [
            P("Este procedimiento indica cómo responder a las alarmas generadas por el sistema de telemetría. "
              "Cada alarma tiene una de dos severidades, según el umbral que supere el sensor:"),
            table([
                ["Severidad", "Condición", "Tiempo máximo de respuesta", "Orden asociada"],
                ["Alerta", "El valor supera el umbral de alerta del sensor", "24 horas", "Correctiva de prioridad media"],
                ["Crítica", "El valor supera el umbral crítico del sensor", "2 horas", "Correctiva de prioridad alta"],
            ]),
            Spacer(1, 8),
            P("El tiempo de respuesta se cuenta desde el inicio de la alarma. Una alarma que sigue abierta al "
              "cambio de turno se informa explícitamente al turno entrante."),
        ]),
        ("2. Alarmas de vibración", [
            P("Los umbrales de referencia son 4,5 mm/s de alerta y 7,1 mm/s crítico para bombas, motores y "
              "ventiladores, y 5,6 mm/s de alerta y 9,0 mm/s crítico para compresores."),
            P("<b>Alarma de alerta:</b>"),
            *B(["Confirmar la lectura con un segundo instrumento portátil.",
                "Inspeccionar fijaciones, base y acoples.",
                "Programar la verificación de alineación y del estado de los rodamientos dentro de las 24 horas."]),
            P("<b>Alarma crítica:</b>"),
            *B(["Reducir la carga del equipo de inmediato y avisar al supervisor.",
                "Inspeccionar rodamientos, alineación, desbalance y aflojamiento mecánico.",
                "Si la vibración no baja del umbral crítico en 30 minutos, detener el equipo mediante el procedimiento de bloqueo y etiquetado.",
                "Abrir una orden correctiva de prioridad alta y asignar un técnico de especialidad mecánica."]),
            P("En compresores como el C-201, una vibración crítica sostenida obliga además a revisar el acople "
              "y el estado del aceite antes de volver a arrancar."),
        ]),
        ("3. Alarmas de temperatura", [
            P("Los umbrales de referencia son 80 a 85 grados C de alerta y 15 grados más para el crítico en "
              "motores, bombas y compresores. Los transformadores tienen 85 grados C de alerta y 105 grados C "
              "crítico."),
            P("<b>Alarma de alerta:</b>"),
            *B(["Verificar la ventilación y que las rejillas estén libres.",
                "Revisar el nivel y el estado de la lubricación.",
                "Medir la corriente para descartar sobrecarga."]),
            P("<b>Alarma crítica:</b>"),
            *B(["Reducir la carga y revisar la causa del calentamiento.",
                "En un motor, si la temperatura no baja en 30 minutos, detenerlo para evitar daño del bobinado.",
                "En un transformador, avisar al supervisor eléctrico y no volver a cargarlo hasta una inspección termográfica.",
                "Asignar un técnico de especialidad lubricación o eléctrica según la causa."]),
        ]),
        ("4. Alarmas de presión y de corriente", [
            P("<b>Presión.</b> Los umbrales son 8,0 bar de alerta y 10,0 bar crítico en bombas, y 8,5 bar de "
              "alerta y 10,5 bar crítico en compresores."),
            *B(["Alerta: revisar filtros, válvulas y el estado de los sellos.",
                "Crítica: aliviar la presión por la válvula de seguridad, detener la fuente de presión y abrir una orden de prioridad alta con un técnico de instrumentación."]),
            P("<b>Corriente.</b> El umbral crítico es 1,2 veces el umbral de alerta del sensor."),
            *B(["Alerta: comparar con la corriente de placa y revisar la carga mecánica.",
                "Crítica: reducir la carga, revisar conexiones y bornes, y abrir una orden de prioridad alta con un técnico eléctrico."]),
        ]),
        ("5. Cierre de la alarma", [
            P("Una alarma se considera cerrada cuando el valor del sensor vuelve por debajo del umbral de "
              "alerta y se mantiene así durante al menos dos lecturas consecutivas."),
            *B(["Registrar en la orden la causa encontrada y la acción realizada.",
                "Si la causa no se identificó, mantener la orden en curso y programar una nueva revisión en 7 días.",
                "Si la misma alarma se repite tres veces en un mes sobre el mismo equipo, escalar al ingeniero de mantenimiento para un análisis de causa raíz."]),
        ]),
    ]
    build("procedimiento_respuesta_alarmas.pdf", "PRO-002", "Procedimiento de Respuesta a Alarmas",
          "Sistema de telemetría de la planta", sections)


def politica_ordenes():
    sections = [
        ("1. Prioridades y plazos de atención", [
            P("Toda orden de mantenimiento tiene una prioridad que define el plazo máximo para iniciar el trabajo."),
            table([
                ["Prioridad", "Cuando se usa", "Plazo para iniciar el trabajo"],
                ["Alta", "Alarma crítica, equipo de criticidad alta detenido o riesgo para las personas", "4 horas"],
                ["Media", "Alarma de alerta o falla que no detiene el proceso", "3 días"],
                ["Baja", "Mejoras y tareas sin impacto en la operación", "15 días"],
            ]),
            Spacer(1, 8),
            P("Las órdenes preventivas toman la prioridad media, salvo en equipos de criticidad baja, que usan "
              "prioridad baja."),
        ]),
        ("2. Asignación de técnicos", [
            P("La asignación considera la especialidad del técnico y la causa de la orden:"),
            *B(["Vibración: especialidad mecánica.",
                "Temperatura: especialidad lubricación o mecánica.",
                "Presión: especialidad instrumentación.",
                "Corriente: especialidad eléctrica."]),
            P("Las órdenes de prioridad alta se asignan al técnico disponible del turno en curso, aunque su "
              "especialidad no coincida, y se acompañan de un segundo técnico de la especialidad correcta apenas "
              "esté disponible."),
        ]),
        ("3. Bloqueo y etiquetado antes de intervenir", [
            P("Ningún equipo se interviene sin aplicar el procedimiento de bloqueo y etiquetado. Los pasos son:"),
            *B(["Avisar al operador del área y al supervisor.",
                "Detener el equipo por su parada normal.",
                "Aislar todas las fuentes de energía eléctrica, neumática e hidráulica.",
                "Colocar el candado personal y la etiqueta con nombre y fecha.",
                "Liberar la energía residual y verificar la ausencia de energía antes de comenzar.",
                "Al terminar, retirar solo el candado propio y avisar al operador antes de reenergizar."]),
            P("Los elementos de protección personal mínimos son casco, anteojos de seguridad, guantes y calzado "
              "de seguridad. Para trabajos en transformadores se agregan guantes dieléctricos y protección facial."),
        ]),
        ("4. Cierre de una orden", [
            P("Una orden solo puede pasar a estado cerrada cuando incluye:"),
            *B(["La descripción del trabajo realizado y la causa encontrada.",
                "Las horas trabajadas.",
                "Los repuestos utilizados, si los hubo.",
                "La confirmación del operador de que el equipo funciona con normalidad."]),
            P("Las órdenes correctivas originadas por una alarma se cierran solo después de que la alarma haya "
              "terminado. Las órdenes que superan el plazo de su prioridad sin iniciarse se informan en la "
              "reunión semanal de mantenimiento."),
        ]),
    ]
    build("politica_gestion_ordenes.pdf", "POL-003", "Política de Gestión de Órdenes de Mantenimiento",
          "Prioridades, asignación, seguridad y cierre", sections)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    manual_mantenimiento()
    procedimiento_alarmas()
    politica_ordenes()
    for p in sorted(OUT.glob("*.pdf")):
        print(p.name, p.stat().st_size, "bytes")


if __name__ == "__main__":
    main()
