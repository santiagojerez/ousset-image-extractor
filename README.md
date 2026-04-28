# ousset-image-extractor

Script Python que extrae las imágenes del catálogo PDF de **Bodacious** para los productos presentes en un pedido.

## Requisitos

- Python 3.10+
- [pymupdf](https://pymupdf.readthedocs.io/)

```bash
python -m venv .venv
source .venv/bin/activate
pip install pymupdf
```

## Uso

```bash
python extract.py \
  --catalog "files/CATALOGO INVIERNO BCS 26 (2).pdf" \
  --order   "files/pedido.pdf" \
  --output  output
```

### Argumentos

| Argumento | Descripción | Default |
|-----------|-------------|---------|
| `--catalog` | Ruta al PDF del catálogo | — |
| `--order` | Ruta al PDF del comprobante/pedido | — |
| `--output` | Carpeta de salida | `./output` |
| `--map` | Mapeos manuales de código (ver abajo) | — |

### Salida

```
output/
  A5033RP/
    A5033RP_1.jpg
  A3264BP/
    A3264BP_1.jpg
    A3264BP_2.jpg     ← más de un colorway en el catálogo
  ...
```

### Códigos con discrepancia entre pedido y catálogo

Si el catálogo tiene un código ligeramente distinto al del pedido (typo, número diferente), el script lo reporta con sugerencias al final. Se puede corregir con `--map`:

```bash
python extract.py \
  --catalog "files/catalogo.pdf" \
  --order   "files/pedido.pdf" \
  --map "A3808BCP:A38088CP" "A3176ANORAK:A3175ANORAK"
```

El formato es `CODIGO_EN_PEDIDO:CODIGO_EN_CATALOGO`. Las carpetas de salida siempre se nombran con el código del pedido.

## Estructura del proyecto

```
ousset-image-extractor/
  extract.py    # script principal
  files/        # PDFs de entrada (no versionados)
  output/       # imágenes extraídas (no versionadas)
```
