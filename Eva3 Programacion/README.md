# Viajes Aventura – Evaluación Sumativa 3 (Unidad 4)

Sistema de gestión para una agencia de viajes: destinos, paquetes turísticos, usuarios y reservas.
Python 3.10+ con sólo la librería estándar (sqlite3, hashlib, hmac, secrets, unittest). No requiere instalar paquetes.

## Estructura

```
Eva3 Programacion/
├── README.md
├── src/
│   ├── app.py            Interfaz de consola (menús)
│   ├── servicios.py      Reglas de negocio (clase Agencia)
│   ├── persistencia.py   Repositorio SQLite (CRUD, transacciones)
│   ├── modelos.py        Entidades: Destino, Paquete, Usuario, Reserva
│   ├── validaciones.py   Validación de todas las entradas
│   └── seguridad.py      Hash de claves PBKDF2-HMAC-SHA256
└── tests/
    └── test_sistema.py   Pruebas unitarias y de integración
```

La documentación final del proyecto (requerimientos, modelado, planificación, justificación técnica, uso de IA y código fuente) está en `Informe_Tecnico_ES3_Unidad4_actualizado.docx`.

## Cómo ejecutar

```bash
cd "Eva3 Programacion"
python src/app.py              # crea agencia.db en la carpeta actual
python -m unittest discover -s tests -v
```

Para usar otra base de datos en Windows PowerShell:

```powershell
$env:AGENCIA_DB = "C:\ruta\otra.db"
python src\app.py
```

En Linux o macOS: `AGENCIA_DB=/ruta/otra.db python src/app.py`.

## Seguridad aplicada (criterio 4.1.5)

| Medida | Dónde |
|---|---|
| Claves con PBKDF2-HMAC-SHA256, 310 000 iteraciones y sal aleatoria por usuario | `seguridad.py` |
| Comparación de claves con `hmac.compare_digest` (evita ataques de temporización) | `seguridad.py` |
| Consultas parametrizadas (`?`) para evitar inyección SQL | `persistencia.py` |
| Validación de tipo, largo, formato y rango de cada entrada | `validaciones.py` |
| Mensaje genérico al fallar el login (no revela si el email existe) | `servicios.py › autenticar` |
| Claves de foreign key activas (`PRAGMA foreign_keys`) | `persistencia.py` |
| La clave se lee con `getpass`, sin mostrarse en pantalla | `app.py` |
| Control de acceso por rol: solo el administrador gestiona destinos y paquetes | `servicios.py › _exigir_admin` |
| Bloqueo de 15 minutos tras 5 intentos fallidos de inicio de sesión | `servicios.py › autenticar` |

## Limitaciones conocidas

- No hay control de concurrencia: dos usuarios que reservan el último cupo a la vez podrían sobrepasar el límite. Se documenta en el informe técnico como mejora futura.
- La interfaz es de consola. Un frontend web queda fuera del alcance de esta evaluación.
