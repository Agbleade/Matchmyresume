# Registers a Windows scheduled task that runs the job update every day at 6 AM.
# Run this yourself, once, from the project folder:
#     powershell -ExecutionPolicy Bypass -File scripts\schedule_daily_update.ps1
# To remove it later:
#     Unregister-ScheduledTask -TaskName "MatchMyResume daily update" -Confirm:$false
#
# If the laptop is off at 6 AM the task is skipped; the app shows when the jobs
# are over a day old and has a "Refresh jobs" button.

$project = Split-Path -Parent $PSScriptRoot
$python = Join-Path $project ".venv\Scripts\python.exe"

$action = New-ScheduledTaskAction -Execute $python -Argument "-m jobmatcher.update" -WorkingDirectory $project
$trigger = New-ScheduledTaskTrigger -Daily -At 6am
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -ExecutionTimeLimit (New-TimeSpan -Hours 1)

Register-ScheduledTask -TaskName "MatchMyResume daily update" -Action $action -Trigger $trigger -Settings $settings `
    -Description "Collects, processes and stores today's entry-level job postings for MatchMyResume." | Out-Null

Write-Host "Scheduled: MatchMyResume daily update, every day at 6:00 AM (runs later if the laptop was off)."
