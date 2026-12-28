"""Helpers for the interactive Python lesson. Run from the lab directory."""
from pathlib import Path
import subprocess
import policy
def run(command):
    result=subprocess.run(['wsl.exe','-d','Ubuntu-24.04','--',*command.split()],
                          capture_output=True)
    if result.returncode: raise RuntimeError(result.stderr.decode()[:350])
    print(result.stdout.decode().strip() or 'Done')
def lines(file,first,last):
    for line in Path(file).read_text(encoding='utf8').splitlines()[first-1:last]:
        print(line)
def ask(number):
    print(policy.cases[number-1][0])
    return policy.propose(number)
def lookup(client,name):
    run('docker exec telltaledns-demo-'+client+' dig @10.203.67.2 '+name+' A +noall +answer')
