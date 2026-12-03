# Cambios

## 1.1.0 (2026-12-03)

Ventana nueva (PySide6 / Qt en lugar de Tkinter).

- Historial local: las transcripciones quedan guardadas en `datos/historial.db` y siguen ahí al reabrir el programa.
- Carpetas propias: crear, renombrar y borrar; arrastrar resultados encima de una carpeta para moverlos.
- Arrastrar resultados al escritorio o al Explorador crea un `.txt` por cada uno.
- Cola de audios: se pueden agregar más mientras transcribe, quitar uno o detener todo.
- Buscador en todo el historial.
- El mismo audio no se transcribe dos veces (se reconoce por su contenido).
- El texto se puede corregir a mano y se guarda solo.
- "Con tiempos" ya no hay que elegirlo antes: se activa o desactiva en cualquier momento.
- Tema claro u oscuro según el sistema.

## 1.0.0 (2026-10-08)

Primera versión.

- Ventana para transcribir audios: botón "Seleccionar audio...", arrastrar y soltar, copiar, guardar y cancelar.
- Transcripción local con Whisper large-v3-turbo (faster-whisper), sin internet después de la primera vez.
- Modo "Rápido" con el modelo small y opción "Con tiempos".
- El título de la ventana muestra el avance.
- Abrir audios soltándolos encima del ícono del programa.
- Uso desde la terminal con `transcribir.py`.
- Programa portable para Windows y Linux, con licencias de terceros incluidas.
