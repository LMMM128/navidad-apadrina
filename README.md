# Navidad que abraza

Landing interactiva para apadrinar regalos navideños.

## Ejecutar

Abre `index.html` directamente en el navegador o sirve la carpeta con cualquier servidor estático:

```bash
python3 -m http.server 8080
```

La selección se guarda en `localStorage` para simular persistencia durante la sesión. La integración real con Supabase puede añadirse reemplazando las operaciones de `app.js` por consultas a las tablas `ninos` y `regalos`.

## Backend centralizado

El backend incluido usa SQLite y la biblioteca estándar de Python:

```bash
export ADMIN_TOKEN="pon-un-token-seguro"
python3 backend.py
```

La base `navidad.db` se crea automáticamente. Endpoints:

- `GET /api/children`
- `POST /api/sponsors`
- `DELETE /api/children/:id` con header `X-Admin-Token`

El `POST` usa una transacción y rechaza regalos que ya fueron apartados.

## Desplegar en Railway

Sube esta carpeta a un repositorio GitHub y crea un servicio desde ese repositorio en Railway.
Configura estas variables en **Variables**:

```text
ADMIN_TOKEN=un-token-seguro-y-largo
DB_PATH=/data/navidad.db
```

Railway asigna automáticamente `PORT`; `backend.py` ya lo utiliza. Para no perder la base al redeploy, agrega un **Volume** montado en `/data`.
