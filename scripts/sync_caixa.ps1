$ErrorActionPreference = "Continue"

$RepoDir = "d:\Projetos\Ciência de Dados\Projeto_Mega_Scraper_2.0"
$LogDir = Join-Path $env:LOCALAPPDATA "MegaSenaAnalytics"
$LogFile = Join-Path $LogDir "sync_caixa.log"

New-Item -ItemType Directory -Path $LogDir -Force | Out-Null

function Write-Log {
    param([string]$Message)
    $ts = (Get-Date).ToString("yyyy-MM-dd HH:mm:ss")
    Add-Content -Path $LogFile -Value "[$ts] $Message" -Encoding UTF8
}

function Invoke-Native {
    param(
        [string]$Label,
        [scriptblock]$Command
    )
    $prev = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    try {
        & $Command 2>&1 | ForEach-Object { Write-Log "${Label}: $_" }
        return $LASTEXITCODE
    }
    finally {
        $ErrorActionPreference = $prev
    }
}

Write-Log "=== Inicio da sincronizacao oficial com a Caixa ==="

try {
    Set-Location -Path $RepoDir

    $dirty = git status --porcelain
    if ($dirty) {
        Write-Log "Repositorio local possui alteracoes pendentes. Sincronizacao abortada para seguranca."
        exit 0
    }

    $rc = Invoke-Native "git pull" { git pull --rebase origin main }
    if ($rc -ne 0) {
        Write-Log "ERRO: git pull --rebase falhou (codigo $rc)."
        exit 1
    }

    $py = Join-Path $RepoDir ".venv\Scripts\python.exe"
    $pytest = Join-Path $RepoDir ".venv\Scripts\pytest.exe"

    $rc = Invoke-Native "pipeline" { & $py -m src.pipeline }
    if ($rc -ne 0) {
        Write-Log "ERRO: pipeline falhou (codigo $rc). Restaurando data/processed/."
        git checkout -- data/processed/ 2>$null | Out-Null
        exit 1
    }

    $checkScript = @'
import json, subprocess
from pathlib import Path

keys = [
    "ultimo_concurso",
    "total_concursos",
    "total_edicoes_virada",
    "total_registros_uf",
    "proximo_concurso",
    "data_proximo_concurso",
    "estimativa_proximo_premio",
    "acumulado_mega_virada",
]
new_meta = json.loads(Path("data/processed/metadata.json").read_text(encoding="utf-8"))
try:
    old_raw = subprocess.check_output(["git", "show", "HEAD:data/processed/metadata.json"], text=True, encoding="utf-8")
    old_meta = json.loads(old_raw)
except Exception:
    old_meta = {}

changed = any(new_meta.get(k) != old_meta.get(k) for k in keys)
ultimo = new_meta.get("ultimo_concurso", "")
print(f"{str(changed).lower()}|{ultimo}")
'@
    $resLine = ($checkScript | & $py -).Trim()
    $parts = $resLine.Split("|")
    $changed = $parts[0]
    $ultimo = if ($parts.Length -gt 1) { $parts[1] } else { "desconhecido" }

    if ($changed -ne "true") {
        git checkout -- data/processed/ 2>$null | Out-Null
        Write-Log "Base ja atualizada (nenhum concurso novo ou mudanca de estimativa)."
        exit 0
    }

    Write-Log "Mudanca detectada (ultimo concurso: $ultimo). Executando pytest..."
    $rc = Invoke-Native "pytest" { & $pytest -v }
    if ($rc -ne 0) {
        Write-Log "ERRO: pytest falhou; alteracoes descartadas."
        git checkout -- data/processed/ 2>$null | Out-Null
        exit 1
    }

    git add data/processed/megasena.parquet data/processed/megasena_uf_ganhadores.parquet data/processed/metadata.json
    $rc = Invoke-Native "git commit" { git commit -m "chore(data): atualizar base oficial da Mega-Sena (concurso $ultimo)" }
    if ($rc -ne 0) {
        Write-Log "ERRO: git commit falhou."
        exit 1
    }

    $rc = Invoke-Native "git push" { git push origin main }
    if ($rc -ne 0) {
        Write-Log "ERRO: git push falhou (codigo $rc)."
        exit 1
    }

    Write-Log "Sincronizacao concluida e enviada com sucesso (concurso $ultimo)."
    exit 0
}
catch {
    Write-Log "EXCECAO: $($_.Exception.Message)"
    exit 1
}
