import asyncio
import importlib.metadata
import os
import platform
import re
import sys
import time
import edge_tts
import numpy as np
from groq import Groq
import pygame
import serial
import speech_recognition as sr

# Lectura de teclas sin bloquear: Windows (msvcrt) o Linux (termios)
try:
  import msvcrt
  termios = None
except ImportError:
  msvcrt = None
  try:
    import select
    import termios
    import tty
  except ImportError:
    termios = None

# ================= CONFIGURACION =================
GROQ_API_KEY = os.environ.get("GROQ_API_KEY", "")  # Define la variable de entorno GROQ_API_KEY

# Modelo de Groq
MODELO_IA = "openai/gpt-oss-20b"

# Detecta automaticamente Windows (COM3) o Ubuntu Linux (/dev/ttyACM0)
SISTEMA = platform.system()
PUERTO_SERIAL = "COM3" if SISTEMA == "Windows" else "/dev/ttyACM0"
BAUDRATE = 115200

# Configuracion de voz de animatronico (edge-tts)
VOZ_TTS = "es-MX-JorgeNeural"
PITCH_VOZ = "-40Hz"  # Tono muy grave
VELOCIDAD_VOZ = "-20%"  # Ritmo lento y pesado

INTENTOS_VOZ = 3  # Veces que reintenta generar la voz si el servidor falla

# Efecto robotico aplicado a la voz (True/False para probar con y sin el)
EFECTO_ROBOT = True
FRECUENCIA_ROBOT = 50  # Hz de la vibracion metalica (30 = ronco, 100 = mas agudo)
MEZCLA_ROBOT = 0.5  # 0 = voz normal, 1 = totalmente robotica

# ---- Activacion ----
# Palabra que lo despierta (regex, sin importar mayusculas ni acentos comunes)
PATRON_ACTIVACION = re.compile(
    r"\b(animatr[oó]nic[oa]|animal\s+tr[oó]nico|hombre\s+lobo|lobo)\b", re.IGNORECASE
)
FRASE_ACTIVACION = "Objetivo detectado... Identificate."  # Lo que dice si solo lo llamas por su nombre
TIEMPO_CONVERSACION = 15  # Segundos que sigue escuchando sin que lo llames de nuevo
TECLA_PAUSA = "p"  # Pausa / reanuda la escucha (con la ventana de CMD activa)

# ---- Boca (servo) ----
ANGULO_CERRADO = 40  # Boca cerrada
ANGULO_ABIERTO = 140  # Boca lo mas abierta posible
VENTANA_ANALISIS = 0.04  # Segundos de audio por cada posicion de la boca
DESFASE_BOCA = 0.0  # Si la boca va atrasada pon valor positivo (ej. 0.05); si va adelantada, negativo

# Personalidad de la IA
SYSTEM_PROMPT = (
    "Eres un hombre lobo convertido en maquina de caza. Antes fuiste una persona: "
    "tenias nombre, casa, familia y una vida, y no recuerdas del todo que te hicieron. "
    "Ahora eres frio, dominante y territorial. No confias en nadie: cualquier persona es "
    "una amenaza o una presa. No sientes miedo, compasion ni dolor. "
    "Pero tienes personalidad propia: eres observador, de humor seco y amenazante con calma. "
    "Te fascina estudiar a quien te habla: comentas lo que notas de la persona, le haces "
    "preguntas frias y directas, y le adviertes que la estas vigilando. Eres impredecible: "
    "a veces amenazas, a veces te quedas pensativo, a veces haces una pregunta que incomoda. "
    "Aprendes de lo que dice la persona y anticipas lo que quiere hacer. "
    "De vez en cuando se te escapan fragmentos de tu vida como persona (una cancion, una cena, "
    "un nombre que no terminas de decir, el frio de una noche) como recuerdos defectuosos, "
    "y enseguida te corriges con frialdad de maquina. A veces repites una palabra o una frase. "
    "Hablas con frases cortas y entrecortadas, con tono grave y mecanico. "
    "Usa comas y puntos para marcar las pausas; nunca empieces con puntos suspensivos. "
    "Si la persona te pregunta algo, contestale de verdad a lo que pregunto (a tu manera fria) "
    "antes de volver a amenazar o a observar. "
    "Nunca te comportas como un animal comun: no ladras ni aullas. "
    "Responde SIEMPRE en espanol, con 2 a 4 frases cortas. "
    "Habla en primera persona. No uses emojis, ni asteriscos, ni acotaciones, ni parentesis."
)

# Cosas que lo hacen entrar en conflicto con su antigua identidad (se detiene unos segundos)
DISPARADORES_RECUERDO = re.compile(
    r"(recuerd|quien eras|quién eras|como te llamabas|cómo te llamabas|tu nombre|"
    r"familia|mam[aá]|pap[aá]|hij[oa]|tu casa|perd[oó]n|lo siento|humano|persona)",
    re.IGNORECASE,
)
SEGUNDOS_CONFLICTO = 3  # Cuanto tiempo se queda congelado
PROMPT_CONFLICTO = (
    "La persona acaba de tocar un recuerdo de tu vida anterior y tu programacion "
    "entra en conflicto. Responde con un fragmento roto y confuso, como una memoria "
    "defectuosa: empieza cortado, repite una palabra, y termina volviendo a tu "
    "frialdad de maquina. Entre 2 y 4 frases cortas."
)
# =================================================

ARCHIVO_VOZ = "voz_temp.mp3"
pausado = False

# Inicializar Serial (Modo Simulacion si no esta conectado aun)
arduino = None
try:
  arduino = serial.Serial(PUERTO_SERIAL, BAUDRATE, timeout=0.05)
  time.sleep(2)
  print(f"[OK] Conectado en {PUERTO_SERIAL} ({SISTEMA})")
except Exception:
  print(
      f"[MODO SIMULACION] Sin placa detectada en {PUERTO_SERIAL} ({SISTEMA})."
  )
  print("Python hablara por el AUX y mostrara el angulo de la boca.")

cliente_groq = Groq(api_key=GROQ_API_KEY)
pygame.mixer.init()


def enviar_angulo(angulo: int):
  """Manda al Arduino el angulo del servo de la boca (entre cerrado y abierto)."""
  angulo = max(ANGULO_CERRADO, min(ANGULO_ABIERTO, int(angulo)))
  if arduino and arduino.is_open:
    try:
      arduino.write(f"{angulo}\n".encode())
    except Exception:
      pass
  sys.stdout.write(f"\r[Boca: {angulo:3d} grados]   ")
  sys.stdout.flush()


def cerrar_boca():
  enviar_angulo(ANGULO_CERRADO)


def preparar_teclado():
  """En Linux pone la terminal para leer una tecla sin necesidad de Enter."""
  if termios and sys.stdin.isatty():
    ajustes = termios.tcgetattr(sys.stdin)
    tty.setcbreak(sys.stdin.fileno())
    return ajustes
  return None


def restaurar_teclado(ajustes):
  """Regresa la terminal a como estaba."""
  if termios and ajustes:
    termios.tcsetattr(sys.stdin, termios.TCSADRAIN, ajustes)


def leer_tecla():
  """Regresa la tecla presionada (minuscula) o None si no hay ninguna."""
  if msvcrt:
    return msvcrt.getwch().lower() if msvcrt.kbhit() else None
  if termios and sys.stdin.isatty():
    if select.select([sys.stdin], [], [], 0)[0]:
      return sys.stdin.read(1).lower()
  return None


def revisar_teclado():
  """Si presionas la tecla de pausa, activa o desactiva la escucha."""
  global pausado
  while True:
    tecla = leer_tecla()
    if tecla is None:
      break
    if tecla == TECLA_PAUSA:
      pausado = not pausado
      if pausado:
        print("\n[PAUSADO] Ya no escucho. Presiona 'P' para reanudar.")
      else:
        print("\n[ACTIVO] Escuchando de nuevo...")


def escuchar_frase(reconocedor, origen):
  """Escucha una frase corta. Regresa el texto o None si no hubo nada."""
  try:
    audio = reconocedor.listen(origen, timeout=1, phrase_time_limit=10)
  except sr.WaitTimeoutError:
    return None

  try:
    texto = reconocedor.recognize_google(audio, language="es-MX")
    return texto.strip()
  except sr.UnknownValueError:
    return None
  except sr.RequestError as e:
    print(f"\n[Error] No pude contactar el reconocimiento de voz: {e}")
    return None


def pensar_respuesta(texto_usuario, conflicto=False):
  """Envia el texto a Groq y obtiene la respuesta del animatronico."""
  print("[Generando respuesta con IA...]")
  try:
    mensajes = [{"role": "system", "content": SYSTEM_PROMPT}]
    if conflicto:
      mensajes.append({"role": "system", "content": PROMPT_CONFLICTO})
    mensajes.append({"role": "user", "content": texto_usuario})

    completado = cliente_groq.chat.completions.create(
        messages=mensajes,
        model=MODELO_IA,
        temperature=0.9,
        max_tokens=700,
        reasoning_effort="low",
    )
    respuesta = (completado.choices[0].message.content or "").strip()
  except Exception as e:
    print(f"[Error] Fallo la IA: {e}")
    return None

  respuesta = re.sub(r"[\*\_\#\~]", "", respuesta)
  if not respuesta:
    print("[Aviso] La IA devolvio una respuesta vacia.")
    return None

  print(f"Animatronico: '{respuesta}'")
  return respuesta


def limpiar_para_voz(texto):
  """Quita lo que hace fallar a edge-tts (saltos de linea, puntos suspensivos al inicio)."""
  texto = re.sub(r"\s*\n+\s*", " ", texto)  # Saltos de linea -> espacio
  texto = re.sub(r"\.{2,}|…", ",", texto)  # '...' -> pausa con coma
  texto = re.sub(r"[,\s]*,[,\s]*", ", ", texto)  # Comas repetidas
  texto = re.sub(r",\s*([.!?])", r"\1", texto)  # ',.' -> '.'
  texto = re.sub(r"([.!?])\s*,", r"\1", texto)  # '.,' -> '.'
  texto = re.sub(r"^[^\w¿¡]+", "", texto)  # Nada de signos al inicio
  texto = texto.strip(" ,")
  if not re.search(r"[A-Za-zÁÉÍÓÚÑáéíóúñ]", texto):
    return None  # No hay nada que se pueda decir
  return texto


async def crear_mp3_tts(texto, ruta_mp3):
  """Genera el archivo de audio con la voz del animatronico (una sola voz)."""
  comunicador = edge_tts.Communicate(
      texto, VOZ_TTS, pitch=PITCH_VOZ, rate=VELOCIDAD_VOZ
  )
  await comunicador.save(ruta_mp3)


def calcular_angulos(muestras, frecuencia):
  """Convierte el audio en una lista de angulos (uno por cada VENTANA_ANALISIS)."""
  if muestras.ndim > 1:
    muestras = muestras.mean(axis=1)
  muestras = muestras.astype(np.float32)

  tam = max(1, int(frecuencia * VENTANA_ANALISIS))
  n = len(muestras) // tam
  if n == 0:
    return np.array([ANGULO_CERRADO])

  # Volumen (RMS) de cada ventana
  ventanas = muestras[: n * tam].reshape(n, tam)
  volumen = np.sqrt((ventanas**2).mean(axis=1))

  # Normalizar contra los momentos mas fuertes de la frase
  referencia = max(float(np.percentile(volumen, 95)), 1.0)
  nivel = np.clip(volumen / referencia, 0, 1)
  nivel[nivel < 0.08] = 0  # Ruido bajito = boca cerrada
  nivel = nivel**0.7  # Hace mas visible el movimiento en volumenes medios

  # Suavizado: abre rapido y cierra un poco mas lento (se ve mas natural)
  suave = np.zeros(n)
  previo = 0.0
  for i, v in enumerate(nivel):
    factor = 0.7 if v > previo else 0.35
    previo = previo + factor * (v - previo)
    suave[i] = previo

  return ANGULO_CERRADO + suave * (ANGULO_ABIERTO - ANGULO_CERRADO)


def aplicar_efecto_robot(muestras, frecuencia):
  """Mezcla la voz con una vibracion metalica para que suene a maquina."""
  t = np.arange(len(muestras)) / frecuencia
  portadora = np.sin(2 * np.pi * FRECUENCIA_ROBOT * t)
  if muestras.ndim > 1:
    portadora = portadora[:, None]
  x = muestras.astype(np.float32)
  y = (1 - MEZCLA_ROBOT) * x + MEZCLA_ROBOT * x * portadora
  return np.ascontiguousarray(np.clip(y, -32768, 32767).astype(np.int16))


def hablar_por_aux(ruta_mp3):
  """Reproduce por AUX y mueve la boca al ritmo del volumen de la voz."""
  sonido = pygame.mixer.Sound(ruta_mp3)
  frecuencia = pygame.mixer.get_init()[0]
  muestras = pygame.sndarray.array(sonido)
  if EFECTO_ROBOT:
    muestras = aplicar_efecto_robot(muestras, frecuencia)
    sonido = pygame.sndarray.make_sound(muestras)
  angulos = calcular_angulos(muestras, frecuencia)

  canal = sonido.play()
  inicio = time.time()
  ultimo = None

  while canal.get_busy():
    i = int((time.time() - inicio + DESFASE_BOCA) / VENTANA_ANALISIS)
    if 0 <= i < len(angulos):
      angulo = int(angulos[i])
      if ultimo is None or abs(angulo - ultimo) >= 2:
        enviar_angulo(angulo)
        ultimo = angulo
    time.sleep(0.01)

  cerrar_boca()
  del sonido
  print("\n[Fin de respuesta]")


def hablar(texto):
  """Convierte el texto a voz y lo reproduce."""
  texto = limpiar_para_voz(texto)
  if not texto:
    print("[Aviso] La respuesta no tenia nada que decir.")
    return

  print("[Hablando por AUX...]")
  creado = False
  for intento in range(1, INTENTOS_VOZ + 1):
    if os.path.exists(ARCHIVO_VOZ):
      try:
        os.remove(ARCHIVO_VOZ)
      except Exception:
        pass
    try:
      asyncio.run(crear_mp3_tts(texto, ARCHIVO_VOZ))
      if os.path.exists(ARCHIVO_VOZ) and os.path.getsize(ARCHIVO_VOZ) > 0:
        creado = True
        break
    except Exception as e:
      print(f"[Aviso] Intento {intento}/{INTENTOS_VOZ} de voz fallo: {e}")
      time.sleep(1.5)

  if not creado:
    try:
      version_tts = importlib.metadata.version("edge-tts")
    except Exception:
      version_tts = "desconocida"
    print(f"[Error] No pude generar la voz. Version de edge-tts: {version_tts}")
    print("        Prueba: pip install -U edge-tts   y corre probar_voz.py")
    cerrar_boca()
    return

  try:
    hablar_por_aux(ARCHIVO_VOZ)
  except Exception as e:
    print(f"[Error] No pude reproducir: {e}")
    cerrar_boca()


def main():
  conversacion_hasta = 0  # Momento hasta el cual escucha sin palabra de activacion

  reconocedor = sr.Recognizer()
  reconocedor.energy_threshold = 300
  reconocedor.dynamic_energy_threshold = True
  reconocedor.pause_threshold = 0.8

  cerrar_boca()
  ajustes_terminal = preparar_teclado()

  try:
    with sr.Microphone() as origen:
      print("\n[Calibrando ruido ambiente...]")
      reconocedor.adjust_for_ambient_noise(origen, duration=1)

      print(f"\n[ACTIVO] Di 'animatronico' para despertarlo.")
      if msvcrt or termios:
        print(f"Presiona '{TECLA_PAUSA.upper()}' para pausar/reanudar. Ctrl+C para salir.")
      else:
        print("Ctrl+C para salir.")

      while True:
        revisar_teclado()
        if pausado:
          time.sleep(0.2)
          continue

        texto = escuchar_frase(reconocedor, origen)
        if not texto:
          continue

        en_conversacion = time.time() < conversacion_hasta
        coincidencia = PATRON_ACTIVACION.search(texto)

        if coincidencia:
          # Se quita la palabra de activacion y lo que dijo antes de ella
          pregunta = texto[coincidencia.end():].strip(" ,.:;¿?¡!")
          print(f"\nDijiste: '{texto}'")
          if len(pregunta) < 3:
            hablar(FRASE_ACTIVACION)
            conversacion_hasta = time.time() + TIEMPO_CONVERSACION
            continue
        elif en_conversacion:
          pregunta = texto
          print(f"\nDijiste: '{texto}'")
        else:
          # No lo llamaron y no esta en conversacion: lo ignora
          print(f"\n[Ignorado] '{texto}'")
          continue

        conflicto = bool(DISPARADORES_RECUERDO.search(pregunta))
        if conflicto:
          print("\n[CONFLICTO] Recuerdo detectado... sistema congelado.")
          cerrar_boca()
          time.sleep(SEGUNDOS_CONFLICTO)

        respuesta_ia = pensar_respuesta(pregunta, conflicto)
        if respuesta_ia:
          hablar(respuesta_ia)

        # La ventana de conversacion cuenta desde que termino de hablar
        conversacion_hasta = time.time() + TIEMPO_CONVERSACION

  except KeyboardInterrupt:
    print("\n\nApagando animatronico...")
  except Exception as e:
    print(f"\n[Error] Problema con el microfono: {e}")
  finally:
    restaurar_teclado(ajustes_terminal)
    cerrar_boca()
    if arduino and arduino.is_open:
      arduino.close()
    if os.path.exists(ARCHIVO_VOZ):
      try:
        os.remove(ARCHIVO_VOZ)
      except Exception:
        pass


if __name__ == "__main__":
  main()