"""Choose a Moonraker G-code file and schedule it on Windows."""

import argparse
import base64
from datetime import datetime, timedelta
import json
from pathlib import Path
import subprocess
import sys
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen


def moonraker(url, path, method="GET"):
    request = Request(url + path, data=b"" if method == "POST" else None, method=method)
    with urlopen(request, timeout=15) as response:
        return json.load(response)["result"]


def start_print(url, filename):
    query = urlencode({"filename": filename})
    moonraker(url, "/server/files/metadata?" + query)
    status = moonraker(url, "/printer/objects/query?webhooks&print_stats")["status"]
    if status["webhooks"]["state"] != "ready" or status["print_stats"]["state"] not in {
        "standby", "complete", "cancelled"
    }:
        raise RuntimeError("Printer is busy or unavailable. Print skipped.")
    if moonraker(url, "/printer/print/start?" + query, "POST") != "ok":
        raise RuntimeError("Moonraker did not confirm the print start.")
    print(f"Started {filename}")


def register_task(url, filename, start):
    if sys.platform != "win32":
        raise RuntimeError("Scheduling requires Windows Task Scheduler.")
    worker_args = ["--printer", url, "--start-file", filename]
    if not getattr(sys, "frozen", False):
        worker_args.insert(0, str(Path(__file__).resolve()))
    worker_args = subprocess.list2cmdline(worker_args)
    task_name = "U1 Print " + start.strftime("%Y-%m-%d %H%M")

    def literal(value):
        return "'" + value.replace("'", "''") + "'"

    command = f"""
$ErrorActionPreference = 'Stop'
$name = {literal(task_name)}
$start = [datetime]::ParseExact('{start:%Y-%m-%d %H:%M}', 'yyyy-MM-dd HH:mm',
    [Globalization.CultureInfo]::InvariantCulture)
if ($start -le (Get-Date)) {{ throw 'Start time has already passed.' }}
$action = New-ScheduledTaskAction -Execute {literal(sys.executable)} -Argument {literal(worker_args)}
$trigger = New-ScheduledTaskTrigger -Once -At $start
$user = [Security.Principal.WindowsIdentity]::GetCurrent().Name
$principal = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive
$settings = New-ScheduledTaskSettingsSet -WakeToRun -ExecutionTimeLimit (New-TimeSpan -Minutes 2)
Register-ScheduledTask -TaskName $name -Action $action -Trigger $trigger -Principal $principal -Settings $settings | Out-Null
(Get-ScheduledTaskInfo -TaskName $name).NextRunTime.ToString('yyyy-MM-dd HH:mm')
"""
    encoded = base64.b64encode(command.encode("utf-16-le")).decode("ascii")
    result = subprocess.run(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-EncodedCommand", encoded],
        check=True, capture_output=True, text=True,
    )
    print(f"Scheduled {filename} for {result.stdout.strip()} (Windows local time).")
    print(f"Task Scheduler entry: {task_name}")


def list_print_files(url):
    entries = moonraker(url, "/server/files/list?root=gcodes")
    gcodes = (entry for entry in entries if entry["path"].lower().endswith(".gcode"))
    ordered = sorted(gcodes, key=lambda entry: (
        -(entry.get("modified") or 0), entry["path"].casefold()
    ))
    return [entry["path"] for entry in ordered]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--printer", help="Printer IP or Moonraker URL")
    parser.add_argument("--start-file", help="Start an uploaded G-code file now")
    args = parser.parse_args()
    address = (args.printer or input("Printer IP or Moonraker URL: ")).strip()
    url = (address if "://" in address else "http://" + address).rstrip("/")
    parsed = urlsplit(url)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname or parsed.path or parsed.query or parsed.fragment:
        raise ValueError("Enter an IP or base URL, such as http://192.168.1.123.")
    if args.start_file:
        start_print(url, args.start_file)
        return

    files = list_print_files(url)
    if not files:
        raise RuntimeError("No uploaded G-code files found. Upload a file in Fluidd first.")
    for index, filename in enumerate(files, 1):
        print(f"{index:>3}. {filename}")
    selection = int(input("Choose a file number: "))
    if not 1 <= selection <= len(files):
        raise ValueError("File number is out of range.")
    filename = files[selection - 1]
    when = input("Start time in Windows local time (HH:MM or YYYY-MM-DD HH:MM): ").strip()
    now = datetime.now()
    if len(when) == 5:
        clock = datetime.strptime(when, "%H:%M").time()
        start = datetime.combine(now.date(), clock)
        if start <= now:
            start += timedelta(days=1)
    else:
        start = datetime.strptime(when, "%Y-%m-%d %H:%M")
    if start <= now:
        raise ValueError("Choose a start time in the future.")
    print(f"{filename} will start at {start:%Y-%m-%d %H:%M} (Windows local time).")
    if input("Register this task? [y/N] ").strip().lower() in {"y", "yes"}:
        register_task(url, filename, start)
    else:
        print("Scheduling canceled.")


if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError as error:
        print(error.stderr.strip() or str(error), file=sys.stderr)
        sys.exit(1)
    except (OSError, ValueError, RuntimeError, KeyError, EOFError) as error:
        print(error, file=sys.stderr)
        sys.exit(1)
