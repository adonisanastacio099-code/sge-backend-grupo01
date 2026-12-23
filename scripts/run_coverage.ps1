# Script de ejecución de pruebas unitarias, E2E y cobertura (Tarea T02.04 - SGE Grupo 1)
# Uso desde la raíz del proyecto en Windows PowerShell:
#   .\scripts\run_coverage.ps1

$ErrorActionPreference = "Stop"

$repoRoot = Split-Path -Parent $PSScriptRoot
Set-Location $repoRoot

$venvPython = Join-Path $repoRoot ".venv\Scripts\python.exe"
if (Test-Path $venvPython) {
    $pythonExe = $venvPython
} else {
    $pythonExe = "python"
}

Write-Host "=== 1/6 Limpiando mediciones previas de coverage.py ===" -ForegroundColor Cyan
& $pythonExe -m coverage erase

Write-Host "=== 2/6 Ejecutando doctests directos en app/config/validators.py ===" -ForegroundColor Cyan
& $pythonExe -m doctest -v app/config/validators.py

Write-Host "=== 3/6 Ejecutando suite completa (unitarias + E2E + doctest) bajo coverage.py ===" -ForegroundColor Cyan
& $pythonExe -m coverage run -m pytest -v

Write-Host "=== 4/6 Reporte de cobertura en consola (sentencias y líneas faltantes) ===" -ForegroundColor Cyan
& $pythonExe -m coverage report -m

Write-Host "=== 5/6 Generando reportes HTML (htmlcov/index.html), XML (coverage.xml) y JSON ===" -ForegroundColor Cyan
& $pythonExe -m coverage html
& $pythonExe -m coverage xml
& $pythonExe -m coverage json -o coverage.json

Write-Host "=== 6/6 Cálculo de cobertura por métodos/funciones (requisito >= 60% T02.04) ===" -ForegroundColor Cyan
& $pythonExe -c "
import ast, json, pathlib

data = json.loads(pathlib.Path('coverage.json').read_text(encoding='utf-8'))
total_funcs = 0
covered_funcs = 0
for rel_path, info in sorted(data['files'].items()):
    p = pathlib.Path(rel_path)
    if not p.exists():
        continue
    executed = set(info.get('executed_lines', []))
    tree = ast.parse(p.read_text(encoding='utf-8'), filename=rel_path)
    file_total = 0
    file_cov = 0
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            # Ignorar líneas de firma/docstring; comprobar cuerpo ejecutable
            body_lines = set()
            for stmt in node.body:
                if (
                    isinstance(stmt, ast.Expr)
                    and isinstance(stmt.value, ast.Constant)
                    and isinstance(stmt.value.value, str)
                ):
                    continue
                start = getattr(stmt, 'lineno', None)
                end = getattr(stmt, 'end_lineno', start)
                if start is not None and end is not None:
                    body_lines.update(range(start, end + 1))
            if not body_lines:
                continue
            file_total += 1
            if body_lines & executed:
                file_cov += 1
    if file_total > 0:
        pct = (file_cov / file_total) * 100.0
        print(f'{rel_path:45s}  {file_cov:3d}/{file_total:<3d} metodos ({pct:6.2f}%)')
        total_funcs += file_total
        covered_funcs += file_cov

overall = (covered_funcs / total_funcs * 100.0) if total_funcs else 0.0
print('-' * 72)
print(f'TOTAL METODOS/FUNCIONES CUBIERTOS: {covered_funcs}/{total_funcs} ({overall:.2f}%)')
"

Write-Host ""
Write-Host "Reporte HTML generado en: htmlcov\index.html" -ForegroundColor Green