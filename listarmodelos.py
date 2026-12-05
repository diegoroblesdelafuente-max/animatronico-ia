import os
from groq import Groq

# La clave se lee de la variable de entorno GROQ_API_KEY
cliente = Groq(api_key=os.environ.get("GROQ_API_KEY"))

print("Modelos disponibles en Groq:")
modelos = cliente.models.list()
for m in modelos.data:
    print(f"- {m.id}")