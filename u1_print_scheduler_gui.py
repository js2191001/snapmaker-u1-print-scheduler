"""Desktop interface for the Windows Snapmaker U1 print scheduler."""

from contextlib import redirect_stdout
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from io import StringIO
import json
import re
import subprocess
import sys
from threading import Thread
import tkinter as tk
from tkinter import messagebox, ttk
from urllib.parse import urlsplit
from urllib.request import urlopen

from u1_print_scheduler import list_print_files, main as run_cli, register_task


def discover_printers():
    arp = subprocess.check_output(["arp.exe", "-a"], text=True)
    addresses = set(re.findall(
        r"(?mi)^\s*((?:\d{1,3}\.){3}\d{1,3})\s+[\da-f-]+\s+dynamic\s*$", arp
    ))
    addresses.update(("snapmaker-u1.local", "lava.local"))

    def probe(address):
        try:
            with urlopen(f"http://{address}/server/info", timeout=2) as response:
                if json.load(response).get("result", {}).get("moonraker_version"):
                    return address
        except (OSError, ValueError):
            pass
        return None

    with ThreadPoolExecutor(max_workers=12) as pool:
        return [match for match in pool.map(probe, sorted(addresses)) if match]


def main():
    root = tk.Tk()
    root.title("Snapmaker U1 Print Scheduler")
    root.geometry("800x480")
    root.minsize(520, 350)
    root.columnconfigure(0, weight=1)
    root.rowconfigure(2, weight=1)

    address = tk.StringVar()
    search = tk.StringVar()
    initial_start = (datetime.now() + timedelta(hours=1)).replace(minute=0)
    date = tk.StringVar(value=initial_start.strftime("%Y-%m-%d"))
    time = tk.StringVar(value=initial_start.strftime("%H:%M"))
    status = tk.StringVar(value="Click Refresh files to connect to the printer.")
    files = []
    loaded_url = None
    neighbors = tk.StringVar()

    def discover():
        discover_button.configure(state="disabled")
        status.set("Looking for Moonraker printers on the local network...")

        def finish(matches):
            discover_button.configure(state="normal")
            connection_picker.configure(values=matches)
            if matches:
                address.set(matches[0])
                refresh()
            else:
                status.set("No printer discovered. Enter the IP shown on the printer.")

        def worker():
            try:
                matches = discover_printers()
            except (OSError, subprocess.SubprocessError):
                matches = []
            root.after(0, finish, matches)

        Thread(target=worker, daemon=True).start()

    def printer_url():
        value = address.get().strip()
        url = (value if "://" in value else "http://" + value).rstrip("/")
        parsed = urlsplit(url)
        if parsed.scheme not in {"http", "https"} or not parsed.hostname or parsed.path or parsed.query or parsed.fragment:
            raise ValueError("Enter a printer IP address or base URL.")
        return url

    def update_list(*_):
        term = search.get().strip().casefold()
        visible = [name for name in files if term in name.casefold()]
        listing.delete(0, tk.END)
        if visible:
            listing.insert(tk.END, *visible)
            listing.selection_set(0)
        status.set(f"{len(visible)} of {len(files)} files shown, newest first.")

    def refresh():
        nonlocal files, loaded_url
        try:
            url = printer_url()
            status.set("Loading files from the printer...")
            root.update_idletasks()
            files = list_print_files(url)
            loaded_url = url
            update_list()
        except (OSError, ValueError, KeyError) as error:
            status.set("Could not load files.")
            messagebox.showerror("Printer connection", str(error), parent=root)

    def schedule():
        try:
            url = printer_url()
            if url != loaded_url:
                raise ValueError("Refresh the file list for this printer first.")
            selection = listing.curselection()
            if not selection:
                raise ValueError("Select a G-code file.")
            filename = listing.get(selection[0])
            start = datetime.strptime(f"{date.get()} {time.get()}", "%Y-%m-%d %H:%M")
            if start <= datetime.now():
                raise ValueError("Choose a date and time in the future.")
            if not messagebox.askyesno(
                "Schedule print",
                f"{filename}\n\n{start:%Y-%m-%d %I:%M %p} (Windows local time)\n\nRegister this one-time task?",
                parent=root,
            ):
                return
            output = StringIO()
            with redirect_stdout(output):
                register_task(url, filename, start)
            status.set(f"Scheduled for {start:%Y-%m-%d %H:%M}.")
            messagebox.showinfo("Print scheduled", output.getvalue().strip(), parent=root)
        except subprocess.CalledProcessError as error:
            messagebox.showerror("Scheduling failed", error.stderr.strip() or str(error), parent=root)
        except (RuntimeError, ValueError, OSError) as error:
            messagebox.showerror("Scheduling failed", str(error), parent=root)

    connection = ttk.Frame(root, padding=(12, 12, 12, 4))
    connection.grid(row=0, column=0, sticky="ew")
    connection.columnconfigure(1, weight=1)
    ttk.Label(connection, text="Printer address").grid(row=0, column=0, padx=(0, 8))
    connection_picker = ttk.Combobox(connection, textvariable=address)
    connection_picker.grid(row=0, column=1, sticky="ew")
    connection_picker.bind("<<ComboboxSelected>>", lambda _: refresh())
    discover_button = ttk.Button(connection, text="Discover printer", command=discover)
    discover_button.grid(row=0, column=2, padx=(8, 0))
    ttk.Button(connection, text="Refresh files", command=refresh).grid(row=0, column=3, padx=(8, 0))

    filter_row = ttk.Frame(root, padding=(12, 4))
    filter_row.grid(row=1, column=0, sticky="ew")
    filter_row.columnconfigure(1, weight=1)
    ttk.Label(filter_row, text="Search filenames").grid(row=0, column=0, padx=(0, 8))
    ttk.Entry(filter_row, textvariable=search).grid(row=0, column=1, sticky="ew")

    results = ttk.Frame(root, padding=(12, 4))
    results.grid(row=2, column=0, sticky="nsew")
    results.columnconfigure(0, weight=1)
    results.rowconfigure(0, weight=1)
    listing = tk.Listbox(results, exportselection=False)
    listing.grid(row=0, column=0, sticky="nsew")
    yscroll = ttk.Scrollbar(results, orient="vertical", command=listing.yview)
    yscroll.grid(row=0, column=1, sticky="ns")
    xscroll = ttk.Scrollbar(results, orient="horizontal", command=listing.xview)
    xscroll.grid(row=1, column=0, sticky="ew")
    listing.configure(yscrollcommand=yscroll.set, xscrollcommand=xscroll.set)
    search.trace_add("write", update_list)

    controls = ttk.Frame(root, padding=(12, 4))
    controls.grid(row=3, column=0, sticky="ew")
    controls.columnconfigure(4, weight=1)
    ttk.Label(controls, text="Date (YYYY-MM-DD)").grid(row=0, column=0, padx=(0, 6))
    ttk.Entry(controls, textvariable=date, width=12).grid(row=0, column=1, padx=(0, 12))
    ttk.Label(controls, text="Time (24-hour local)").grid(row=0, column=2, padx=(0, 6))
    ttk.Entry(controls, textvariable=time, width=7).grid(row=0, column=3)
    ttk.Button(controls, text="Schedule selected print", command=schedule).grid(row=0, column=4, sticky="e")
    ttk.Label(root, textvariable=status, padding=(12, 4, 12, 10)).grid(row=4, column=0, sticky="w")
    root.after(100, discover)
    root.mainloop()


if __name__ == "__main__":
    if "--start-file" in sys.argv[1:]:
        run_cli()
    else:
        main()
