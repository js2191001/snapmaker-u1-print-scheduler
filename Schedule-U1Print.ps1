[CmdletBinding()]
param([string]$PrinterUrl)

$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Windows.Forms, System.Drawing

if (-not $PrinterUrl) {
    $neighbors = Get-NetNeighbor -AddressFamily IPv4 |
        Where-Object { $_.State -in 'Reachable', 'Stale', 'Delay', 'Probe' } |
        Select-Object -ExpandProperty IPAddress -Unique
    $printers = foreach ($address in $neighbors) {
        try {
            $candidate = "http://$address"
            $server = Invoke-RestMethod "$candidate/server/info" -TimeoutSec 1
            if ($server.result.moonraker_version) {
                [pscustomobject]@{ Address = $candidate }
            }
        } catch {
            Write-Verbose "No Moonraker response from $address."
        }
    }
    if ($printers) {
        $selectedPrinter = $printers | Out-GridView -Title 'Select a Moonraker printer' -OutputMode Single
        if (-not $selectedPrinter) { return }
        $PrinterUrl = $selectedPrinter.Address
    } else {
        Add-Type -AssemblyName Microsoft.VisualBasic
        $PrinterUrl = [Microsoft.VisualBasic.Interaction]::InputBox(
            'Enter your printer IP address or Moonraker URL.', 'No printer discovered'
        )
        if (-not $PrinterUrl) { return }
    }
}

$PrinterUrl = $PrinterUrl.Trim().TrimEnd('/')
if ($PrinterUrl -notmatch '^https?://') { $PrinterUrl = "http://$PrinterUrl" }
$worker = Join-Path $PSScriptRoot 'Start-U1Print.ps1'
if (-not (Test-Path -LiteralPath $worker)) { throw 'Keep Start-U1Print.ps1 next to this script.' }

$entries = (Invoke-RestMethod "$PrinterUrl/server/files/list?root=gcodes" -TimeoutSec 10).result
$file = $entries | Where-Object path -match '\.gcode$' |
    Sort-Object -Property @{ Expression = 'modified'; Descending = $true }, path |
    Select-Object @{ Name = 'Filename'; Expression = { $_.path } },
        @{ Name = 'Modified'; Expression = {
            if ($_.modified) { [DateTimeOffset]::FromUnixTimeSeconds([long]$_.modified).LocalDateTime }
        } } |
    Out-GridView -Title 'Select a print file (newest first)' -OutputMode Single
if (-not $file) { return }

$form = New-Object Windows.Forms.Form
$form.Text = 'Schedule Snapmaker U1 print'
$form.ClientSize = '470,150'
$form.StartPosition = 'CenterScreen'
$label = New-Object Windows.Forms.Label
$label.Text = $file.Filename
$label.SetBounds(12, 12, 445, 42)
$picker = New-Object Windows.Forms.DateTimePicker
$picker.Format = 'Custom'
$picker.CustomFormat = 'yyyy-MM-dd HH:mm'
$picker.Value = (Get-Date).AddHours(1)
$picker.SetBounds(12, 62, 275, 30)
$button = New-Object Windows.Forms.Button
$button.Text = 'Schedule'
$button.DialogResult = 'OK'
$button.SetBounds(350, 105, 105, 29)
$form.Controls.AddRange(@($label, $picker, $button))
$form.AcceptButton = $button
if ($form.ShowDialog() -ne 'OK') { return }
$pick = $picker.Value
$start = $pick.Date.AddHours($pick.Hour).AddMinutes($pick.Minute)
if ($start -le (Get-Date)) { throw 'Choose a date and time in the future.' }

$name = 'U1 Print ' + $start.ToString('yyyy-MM-dd HHmm')
if (($PrinterUrl + $file.Filename + $worker).Contains('"')) { throw 'Double quotes are unsupported in task arguments.' }
$arguments = '-NoProfile -NonInteractive -File "{0}" -PrinterUrl "{1}" -GcodeFile "{2}"' -f $worker, $PrinterUrl, $file.Filename
$action = New-ScheduledTaskAction -Execute (Join-Path $PSHOME 'powershell.exe') -Argument $arguments
$trigger = New-ScheduledTaskTrigger -Once -At $start
$user = [Security.Principal.WindowsIdentity]::GetCurrent().Name
$principal = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive
$settings = New-ScheduledTaskSettingsSet -WakeToRun -ExecutionTimeLimit (New-TimeSpan -Minutes 2)
Register-ScheduledTask -TaskName $name -Action $action -Trigger $trigger -Principal $principal -Settings $settings | Out-Null
$next = (Get-ScheduledTaskInfo -TaskName $name).NextRunTime
[void][Windows.Forms.MessageBox]::Show("Scheduled for $next (Windows local time).", 'U1 Print Scheduler')
