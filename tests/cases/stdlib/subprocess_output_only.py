"""A program that only reads what a command prints, and never sends it anything."""
import subprocess

print(subprocess.check_output(("echo", "hi"), stderr=subprocess.DEVNULL))
try:
    subprocess.check_output(["no-such-command-here"], stderr=subprocess.DEVNULL)
except (OSError, subprocess.CalledProcessError) as e:
    print(type(e).__name__)
