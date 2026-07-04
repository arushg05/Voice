docker compose up -d
if (-not $?) {
    Write-Error "Docker is unavailable or 'docker compose up -d' failed. Start Docker and try again."
    exit 1
}

$postgresReady = $false
for ($second = 0; $second -lt 30; $second++) {
    docker compose exec db pg_isready -U vocaltrade *> $null
    if ($LASTEXITCODE -eq 0) {
        $postgresReady = $true
        break
    }
    Start-Sleep -Seconds 1
}
if (-not $postgresReady) {
    Write-Error "Postgres did not become ready within 30 seconds."
    exit 1
}

alembic upgrade head
if (-not $?) {
    Write-Error "Database migration failed. The API cannot start without the order_transitions table."
    exit 1
}

$ollamaBaseUrl = if ($env:OLLAMA_BASE_URL) { $env:OLLAMA_BASE_URL.TrimEnd('/') } else { "http://127.0.0.1:11434" }
try {
    Invoke-RestMethod -Uri "$ollamaBaseUrl/api/tags" -Method Get -ErrorAction Stop | Out-Null
} catch {
    Write-Warning "Ollama is unreachable. Text/audio parsing will fail. Run 'ollama serve' and 'ollama pull qwen2.5:7b'."
}

Write-Host "IB Gateway/TWS paper on port 4002 or 7497 is optional; execution falls back to MOCK order ids without it."

if (Get-Command honcho -ErrorAction SilentlyContinue) {
    honcho start -f Procfile.dev
} else {
    Write-Host "honcho was not found. Install it with 'pip install honcho' to manage both processes together."
    Start-Process celery -ArgumentList "-A", "vocaltrade.worker.celery_app", "worker", "--loglevel=info", "--pool=solo" -WindowStyle Hidden
    uvicorn vocaltrade.api.main:app --host 127.0.0.1 --port 8000 --reload
}
