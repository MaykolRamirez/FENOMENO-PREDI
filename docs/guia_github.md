# Guía rápida de GitHub para el equipo

Repositorio: https://github.com/MaykolRamirez/FENOMENO-PREDI · Tablero: https://maykolramirez.github.io/FENOMENO-PREDI/

## 1. Obtener el repositorio

```bash
git clone https://github.com/MaykolRamirez/FENOMENO-PREDI.git
cd FENOMENO-PREDI
```

Para que alguien pueda subir cambios, el dueño lo invita en **Settings → Collaborators → Add people**.

## 2. Trabajar en equipo

| Acción | Comando |
|---|---|
| Traer lo último antes de empezar | `git pull` |
| Crear mi rama | `git checkout -b mi-cambio` |
| Guardar un avance | `git add .` y `git commit -m "Describe el cambio"` |
| Subir mi rama | `git push -u origin mi-cambio` |
| Unir a `main` | En GitHub: **Compare & pull request** → revisar → **Merge** |

Las Actions guardan datos en `main` todos los días. Si `git push` es rechazado, primero `git pull --rebase`.

**Repositorio privado en Colab.** `git clone` pide credenciales. Cada integrante crea un token personal en
GitHub (**Settings → Developer settings → Personal access tokens → Fine-grained**, con acceso solo a
`FENOMENO-PREDI`) y lo guarda en Colab con el ícono de la llave (**Secretos**) con el nombre `GITHUB_TOKEN`.
Luego clona así:

```python
from google.colab import userdata
token = userdata.get("GITHUB_TOKEN")
!git clone https://{token}@github.com/MaykolRamirez/FENOMENO-PREDI.git
```

Nunca pegar el token directamente en el cuaderno ni compartirlo por chat.

## 3. Actualización automática

GitHub actualiza los datos cada día a las 8:20 a. m. (Lima) sin que nadie prenda su computadora (ver la tabla de
workflows del README). Para lanzarla a mano: pestaña **Actions → Actualizar datos → Run workflow**. Si una corrida
sale en rojo, abrirla para ver qué fuente falló; el tablero conserva el último dato válido.

## 4. Prueba prospectiva 2027

El workflow **Base para el modelo** registra cada lunes las predicciones en `data/prospectivo/predicciones.csv`.
La fecha del commit es la constancia de que se hicieron antes de los hechos. Nunca editar ni borrar esas filas, y no
cambiar `src/prediccion_semanal.py` ni `src/modelo_inundacion.py` entre enero y abril de 2027 (doc 3.7).
