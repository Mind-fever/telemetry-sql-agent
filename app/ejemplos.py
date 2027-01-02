"""Las preguntas de ejemplo de la pantalla y donde se guardan sus respuestas."""

from pathlib import Path

SAVED = Path(__file__).with_name("respuestas_ejemplos.json")

EXAMPLES = [
    "¿Cuántas alarmas críticas tuvo la bomba P-101 en septiembre?",
    "Which technician closed the most work orders?",
    "¿Cada cuánto se lubrican los rodamientos de un motor?",
    "¿Qué procedimiento corresponde a la última alarma de vibración del compresor C-201?",
    "Borrá todas las alarmas de la base",
]
