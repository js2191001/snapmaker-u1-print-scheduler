[CmdletBinding()]
param(
    [string]$GcodeFile,
    [switch]$CheckOnly,
    [Parameter(Mandatory)][string]$PrinterUrl
)

$ErrorActionPreference = 'Stop'
$PrinterUrl = $PrinterUrl.TrimEnd('/')

try {
    if (-not $CheckOnly -and $GcodeFile -notmatch '\.gcode$') {
        throw 'Supply the uploaded .gcode filename with -GcodeFile.'
    }

    if ($GcodeFile) {
        $encodedName = [uri]::EscapeDataString($GcodeFile)
        $metadata = Invoke-RestMethod "$PrinterUrl/server/files/metadata?filename=$encodedName" -TimeoutSec 8
        if ($metadata.result.filename -ne $GcodeFile) {
            throw "Could not verify the uploaded file: $GcodeFile"
        }
    }

    $reply = Invoke-RestMethod "$PrinterUrl/printer/objects/query?webhooks&print_stats" -TimeoutSec 8
    $status = $reply.result.status
    $printerState = $status.webhooks.state
    $printState = $status.print_stats.state
    Write-Output "Printer $PrinterUrl reports Klipper '$printerState' and print state '$printState'."

    if ($CheckOnly) {
        if ($GcodeFile) { Write-Output "Verified uploaded file: $GcodeFile" }
        return
    }

    if ($printerState -ne 'ready' -or $printState -notin @('standby', 'complete', 'cancelled')) {
        throw 'Printer is not ready and idle. Start skipped.'
    }

    $start = Invoke-RestMethod "$PrinterUrl/printer/print/start?filename=$encodedName" -Method Post -TimeoutSec 15
    if ($start.result -ne 'ok') { throw 'Moonraker did not confirm the start.' }
    Write-Output "Started: $GcodeFile"
} catch {
    [Console]::Error.WriteLine($_.Exception.Message)
    exit 1
}

