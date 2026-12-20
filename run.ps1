param([switch]$Ai)
Set-Location $PSScriptRoot
if ($Ai) {
  docker compose --profile ai up -d --build
} else {
  docker compose up -d --build
}
exit $LASTEXITCODE
