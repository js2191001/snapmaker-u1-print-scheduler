# Snapmaker U1 Print Scheduler for Windows

Schedule a one-time print from Windows Task Scheduler using an uploaded G-code file and the Snapmaker U1's local Moonraker API.

## Interactive Python setup

Install Python 3 on Windows and keep `u1_print_scheduler.py` in a permanent folder. Upload your sliced G-code to Fluidd, then run:

```powershell
py .\u1_print_scheduler.py --printer http://192.168.1.123
```

Replace the example address with your printer's address, or omit `--printer` to enter it when prompted. Pick a file number and enter a start time in Windows local time. Use `HH:MM` for the next occurrence or `YYYY-MM-DD HH:MM` for a specific date. Review the selection and confirm to register the one-time task. You can cancel a pending print by deleting its **U1 Print** entry in Windows Task Scheduler.

Keep the Python file at the same path, stay signed in to Windows, leave the printer online, and clear its build plate before the start time. If the printer is busy or unreachable at that time, the task fails without retrying. The Python script uses only the standard library.

## PowerShell setup

1. Upload your sliced G-code to Fluidd Jobs and copy its filename. Include the path relative to the G-code folder if the file is in a subfolder.
2. Save Start-U1Print.ps1 to C:\PrintScripts and replace the example IP and filename below. Run a read-only check from a PC on the same network as the printer.

```powershell
powershell.exe -NoProfile -File "C:\PrintScripts\Start-U1Print.ps1" -PrinterUrl "http://192.168.1.123" -GcodeFile "example.gcode" -CheckOnly
```

3. In Windows Task Scheduler, select **Create Basic Task**, choose a **One time** trigger, and select **Start a program**. Use **powershell.exe** as the program and the following arguments.

```text
-NoProfile -NonInteractive -File "C:\PrintScripts\Start-U1Print.ps1" -PrinterUrl "http://192.168.1.123" -GcodeFile "example.gcode"
```

4. Confirm the next run time, clear the build plate, and load the correct filament. Keep the printer online and the PC available at the scheduled time. If the task is configured to run only when you are logged on, stay signed in.

The script verifies the uploaded file, checks that Klipper is ready and the printer is idle, then requests a print start. Busy, paused, or unreachable printers cause the script to exit with an error. The printer status check cannot detect an occupied build plate. Keep the Moonraker endpoint on your local network.

## References

- [Snapmaker U1 Fluidd access](https://wiki.snapmaker.com/en/snapmaker_u1/troubleshooting/Export-Gcode-Files)
- [Moonraker print start API](https://moonraker.readthedocs.io/en/stable/external_api/printer/#start-a-print-job)
