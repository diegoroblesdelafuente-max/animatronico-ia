# Animatrónico conversacional con IA

Script en Python que le da voz y personalidad a un animatrónico: escucha por micrófono, entiende lo que le dicen, responde con un LLM y mueve la boca (un servo) al ritmo de su propia voz.

El personaje es un hombre lobo convertido en máquina de caza: frío, impredecible y con recuerdos rotos de su vida anterior.

## Cómo funciona

1. **Escucha continua** con `SpeechRecognition`. Solo responde cuando lo llaman por su nombre ("animatrónico", "lobo"…) o mientras dura una conversación; se puede pausar con una tecla.
2. **Respuesta** generada con un LLM vía la API de Groq, con un *system prompt* que define la personalidad. Ciertas palabras (familia, su nombre, "perdón"…) lo hacen "entrar en conflicto" y congelarse unos segundos.
3. **Voz** sintetizada con `edge-tts` (voz grave y lenta) y un efecto robótico aplicado con `numpy`.
4. **Boca**: el audio se analiza en ventanas de 40 ms y cada ventana se convierte en un ángulo del servo (40° a 140°), que se manda al Arduino por serial con `pyserial`.

Si no hay placa conectada, corre en modo simulación y muestra el ángulo en consola.

## Hardware

- Arduino con un servo en el pin 9 (`animatronico_servo/animatronico_servo.ino`)
- Micrófono y bocina por AUX

## Uso

```bash
pip install -r requirements.txt
export GROQ_API_KEY="tu_llave"      # En Windows: set GROQ_API_KEY=tu_llave
python animatronico.py
```

Funciona en Windows (COM3) y Ubuntu (`/dev/ttyACM0`); el puerto se detecta solo.

`listarmodelos.py` muestra los modelos disponibles en tu cuenta de Groq.

## Tecnologías

Python 3.12 · Groq API · edge-tts · NumPy · pygame · pyserial · Arduino
