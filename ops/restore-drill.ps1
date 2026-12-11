# Restore the newest (or a named) dump into a scratch database and verify it.
#
#   .\ops\restore-drill.ps1
#   .\ops\restore-drill.ps1 -BackupPath .\backups\chatter2-20261211T030000Z.dump
#   .\ops\restore-drill.ps1 -KeepDrill     # inspect the restored database
#
# This is a safe drill: it never touches the live database. A real restore uses
# the same steps against the production database after stopping the API; see
# docs/RUNBOOK.md.

[CmdletBinding()]
param(
  [string]$Container = "chatter2-postgres-1",
  [string]$DbUser = "chatter",
  [string]$BackupPath,
  [string]$DrillDatabase = "chatter2_restore_drill",
  [switch]$KeepDrill
)

$ErrorActionPreference = "Stop"

if ($DrillDatabase -notmatch "^[a-z][a-z0-9_]{0,62}$") {
  throw "DrillDatabase must be a simple lowercase identifier."
}

$running = docker inspect -f "{{.State.Running}}" $Container 2>$null
if ($LASTEXITCODE -ne 0 -or $running -ne "true") {
  throw "Postgres container '$Container' is not running."
}

if (-not $BackupPath) {
  $backupDir = Join-Path $PSScriptRoot "..\backups"
  $latest = Get-ChildItem -Path $backupDir -Filter "*.dump" -ErrorAction SilentlyContinue |
    Sort-Object LastWriteTime -Descending |
    Select-Object -First 1
  if (-not $latest) {
    throw "No dump found in $backupDir. Run .\ops\backup.ps1 first."
  }
  $BackupPath = $latest.FullName
}
$BackupPath = (Resolve-Path $BackupPath).Path
$inside = "/tmp/chatter-restore-drill.dump"

Write-Host "Restoring $BackupPath into $DrillDatabase..."
docker cp $BackupPath "${Container}:$inside"
if ($LASTEXITCODE -ne 0) {
  throw "docker cp failed."
}

try {
  docker exec $Container psql -U $DbUser -d postgres -v ON_ERROR_STOP=1 -c "DROP DATABASE IF EXISTS $DrillDatabase WITH (FORCE);"
  if ($LASTEXITCODE -ne 0) { throw "could not drop $DrillDatabase." }

  docker exec $Container psql -U $DbUser -d postgres -v ON_ERROR_STOP=1 -c "CREATE DATABASE $DrillDatabase;"
  if ($LASTEXITCODE -ne 0) { throw "could not create $DrillDatabase." }

  docker exec $Container pg_restore -U $DbUser -d $DrillDatabase --no-owner --no-privileges --exit-on-error $inside
  if ($LASTEXITCODE -ne 0) { throw "pg_restore failed." }

  $counts = docker exec $Container psql -U $DbUser -d $DrillDatabase -tA -F "|" -c @"
SELECT
  (SELECT count(*) FROM alembic_version) AS migrations,
  (SELECT count(*) FROM sessions) AS sessions,
  (SELECT count(*) FROM matches) AS matches,
  (SELECT count(*) FROM messages) AS messages,
  (SELECT count(*) FROM reports) AS reports,
  (SELECT count(*) FROM legal_documents WHERE is_current) AS current_policies;
"@
  if ($LASTEXITCODE -ne 0) { throw "sanity query failed." }

  $columns = @("migrations", "sessions", "matches", "messages", "reports", "current_policies")
  $values = $counts.Trim().Split("|")
  Write-Host "Restore verified:"
  for ($i = 0; $i -lt $columns.Count; $i++) {
    Write-Host ("  {0,-16} {1}" -f $columns[$i], $values[$i])
  }

  if ([int]$values[0] -lt 1) {
    throw "The restored database has no alembic version row."
  }
  if ([int]$values[5] -lt 1) {
    throw "The restored database has no current legal policies."
  }

  Write-Host "RESTORE DRILL PASSED"
}
finally {
  docker exec $Container rm -f $inside | Out-Null
  if (-not $KeepDrill) {
    docker exec $Container psql -U $DbUser -d postgres -v ON_ERROR_STOP=1 -c "DROP DATABASE IF EXISTS $DrillDatabase WITH (FORCE);" | Out-Null
  }
  else {
    Write-Host "Kept drill database: $DrillDatabase"
  }
}
