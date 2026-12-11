# Back up the Chatter Postgres database into a verified custom-format dump.
#
#   .\ops\backup.ps1
#   .\ops\backup.ps1 -OutDir D:\backups\chatter -Keep 30
#
# Redis is deliberately not backed up: it only holds queue positions, presence,
# rate-limit counters and the once-per-day retention claim. Losing it costs a
# few seconds of queue state, not user data.

[CmdletBinding()]
param(
  [string]$Container = "chatter2-postgres-1",
  [string]$DbUser = "chatter",
  [string]$Database = "chatter2",
  [string]$OutDir = (Join-Path $PSScriptRoot "..\backups"),
  [int]$Keep = 14
)

$ErrorActionPreference = "Stop"

$running = docker inspect -f "{{.State.Running}}" $Container 2>$null
if ($LASTEXITCODE -ne 0 -or $running -ne "true") {
  throw "Postgres container '$Container' is not running."
}

$OutDir = [System.IO.Path]::GetFullPath($OutDir)
New-Item -ItemType Directory -Force -Path $OutDir | Out-Null

$stamp = (Get-Date).ToUniversalTime().ToString("yyyyMMddTHHmmssZ")
$name = "$Database-$stamp.dump"
$target = Join-Path $OutDir $name
$inside = "/tmp/chatter-$stamp.dump"

Write-Host "Dumping $Database from $Container..."
docker exec $Container pg_dump -U $DbUser -d $Database --format=custom --no-owner --no-privileges --file $inside
if ($LASTEXITCODE -ne 0) {
  throw "pg_dump failed."
}

# Verify the archive inside the container before copying it to the host.
docker exec $Container pg_restore --list $inside | Out-Null
if ($LASTEXITCODE -ne 0) {
  docker exec $Container rm -f $inside | Out-Null
  throw "pg_restore could not read the new dump."
}

docker cp "${Container}:$inside" $target
if ($LASTEXITCODE -ne 0) {
  docker exec $Container rm -f $inside | Out-Null
  throw "docker cp failed for $target."
}
docker exec $Container rm -f $inside | Out-Null

$size = (Get-Item $target).Length
if ($size -le 0) {
  throw "Backup file is empty: $target"
}

Get-ChildItem -Path $OutDir -Filter "$Database-*.dump" |
  Sort-Object LastWriteTime -Descending |
  Select-Object -Skip $Keep |
  ForEach-Object { Remove-Item $_.FullName -Force }

$hash = (Get-FileHash -Algorithm SHA256 $target).Hash
Write-Host ("Backup written: {0} ({1:N2} MB)" -f $target, ($size / 1MB))
Write-Host "SHA256: $hash"
Write-Host "Next: .\ops\restore-drill.ps1 -BackupPath `"$target`""
