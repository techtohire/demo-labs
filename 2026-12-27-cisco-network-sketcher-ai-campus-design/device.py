"""Use the Cisco engine to make the separate device workbook."""
import sys
from pathlib import Path
from campus import folder,master
online=Path("cisco/network-sketcher_online").resolve()
engine=online/"ns_engine"
sys.path[:0]=[str(online),str(engine)]
from ns_engine.nsm_adapter import bootstrap,run_cli
bootstrap()
book=folder/"[DEVICE]Campus.xlsx"
if book.exists():
    raise SystemExit("Move the earlier device workbook first.")
result=run_cli(["export","device_file","--master",str(folder/master)],cwd=str(engine))
if result.returncode or not book.exists():
    print(result.stderr,result.stdout)
    raise SystemExit(1)
print(book.name,book.stat().st_size,"bytes")
from openpyxl import load_workbook
print("Sheets",", ".join(load_workbook(book,read_only=True).sheetnames))
