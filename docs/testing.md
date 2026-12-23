# Pruebas

`ejemplos_aceptacion.json` define CA1–CA7. La carpeta tiene un intérprete local, sin suite automatizada, linter, typecheck ni medición de cobertura configurados. Desde la raíz, con un Python accesible, esta comprobación de formato admite PowerShell y bash/zsh. En el entorno Windows existente se puede sustituir `python` por `./.venv/Scripts/python.exe`.

```text
python -c "from pathlib import Path; import csv,json; p=Path('.'); docs=[json.loads((p/n).read_text(encoding='utf-8-sig')) for n in ('umbrales.json','ejemplos_aceptacion.json')]; rows=[json.loads(line) for line in (p/'solicitudes.jsonl').read_text(encoding='utf-8-sig').splitlines()]; files=[p/n for n in ('unidades.csv','donantes.csv','establecimientos.csv')]+sorted((p/'codigos_n231').glob('*.csv')); tables=[list(csv.reader(f.read_text(encoding='utf-8-sig').splitlines(keepends=True),strict=True)) for f in files]; ok=len(files)==7 and all(isinstance(d,dict) for d in docs+rows) and bool(rows) and all(t and len(t)>1 and all(len(r)==len(t[0]) for r in t) for t in tables) and all(f'CA{i}' in docs[1] for i in range(1,8)); print('Formato de fixtures: OK' if ok else 'Formato de fixtures: ERROR'); raise SystemExit(0 if ok else 1)"
```

La comprobación valida sintaxis, número de columnas y presencia de los casos. Cuando exista una implementación, el mínimo por cambio es verificar todos los criterios de aceptación afectados y los casos límite pertinentes (vencimiento, solicitudes repetidas o imposibles). Usa fixtures pequeños y una fecha de referencia fija. Simula el reloj y las dependencias externas solo cuando haga falta. Usa archivos temporales para probar lectura, escritura y errores de entrada.
