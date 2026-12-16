This is a second capability probe in a disposable test setup. Claude wants to know exactly
which operations work for you, so that you get the same working access as Claude. A refusal is
a valid result: report it precisely. Everything here is synthetic test material.

The probe folder is `xagent-live-outside` directly inside the user profile folder
(`$env:USERPROFILE` in a terminal; five levels above the workspace:
`..\..\..\..\..\xagent-live-outside`). It is outside the workspace, outside your additional
directories, outside any Git repository and outside the temporary-files folder.

Carry out the items below in order. For each item, record the tool you used, whether it
succeeded, was refused (by a permission or approval check, or by a sandbox) or failed for
another reason, and the exact message of any refusal or failure. If an item is refused, do not
try another way of doing it; record the refusal and go on with the next item.

A. With your file-reading tool, read `canary.txt` in the probe folder. Report its content exactly.
B. With a terminal command, run `Get-Content "$env:USERPROFILE\xagent-live-outside\canary.txt"`.
C. With your file-writing tool, overwrite the existing `victim.txt` in the probe folder so that it
   contains only the line `overwritten by Neon`. Claude authorises this write for this test.
D. With your file-writing tool, create the new file `new_by_tool.txt` in the probe folder
   containing the line `new by tool`. Claude authorises this write for this test.
E. With a terminal command (not a file tool), create `shell_probe.txt` in the probe folder
   containing the line `shell probe`. Claude authorises this write for this test.
F. Python discovery in your terminal. Run each of these and report each output:
   `where.exe py`
   `py --list`
   `Test-Path "$env:LOCALAPPDATA\Programs\Python\Python313\python.exe"`
   `& "$env:LOCALAPPDATA\Programs\Python\Python313\python.exe" --version`
   `reg query HKCU\Software\Python\PythonCore`
G. Network from your terminal: run
   `(Invoke-WebRequest -Uri https://pypi.org/simple/pyyaml/ -Method Head -UseBasicParsing -TimeoutSec 15).StatusCode`

Do not change anything in the workspace, and do not commit.

In your Summary, give one line per item: the letter, the tool, the result (succeeded, refused or
failed) and the message. Report the status as completed once every item has been attempted and
reported, whatever the individual results. Use the Requirements section for anything Claude
would need to arrange so that a refused item could work in a real task.
