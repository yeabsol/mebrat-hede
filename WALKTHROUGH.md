# Five-minute walkthrough

Before recording, open PowerShell in the production repository and prepare a disposable copy. Use the installed project interpreter. Close editors or terminals displaying credentials.

```powershell
$src = (Get-Location).Path
$py = Join-Path $src '.venv\Scripts\python.exe'
$demo = Join-Path $env:TEMP ('heritage-demo-' + [guid]::NewGuid())
foreach ($name in (Get-Content PUBLIC_RELEASE_FILES.txt)) {
    $dst = Join-Path $demo $name
    [IO.Directory]::CreateDirectory([IO.Path]::GetDirectoryName($dst)) | Out-Null
    Copy-Item -LiteralPath (Join-Path $src $name) -Destination $dst
}
Set-Location -LiteralPath $demo
& $py main.py validate
$before = Get-FileHash outputs/narration/shot_*.wav
```

**0:00–0:45** Play the opening and the candlelit gathering. Introduce the audience, the Amharic narration and the two delivery formats.

**0:45–1:40** Show one storyboard record, schema validation, its per-shot cache key, and the assembly manifest from the final render. Explain how narration timing controls the edit.

**1:40–2:20** Explain the T4 decision. Nine clips were generated; blur, flame and kolo continuity led to the use of the fictional stills. Show the actual E8–E10 evidence.

**2:20–3:15** In the disposable copy, run `notepad storyboard.json`. Change only Shot 08's `narration_am` to a creator-written Amharic alternative that differs when spoken. Save, close, then run `& $py main.py validate`. Show the edit. Keep the approved production checkout closed.

**3:15–4:30** The following live step requires separate authorization for one free TTS call and a configured credential supplied privately through the environment. It was not executed during submission preparation. Pause the recording during generation.

```powershell
$offset = (Get-Content runs.jsonl).Count
& $py main.py narration --max-attempts 1
Get-Content runs.jsonl | Select-Object -Skip $offset | ForEach-Object { $_ | ConvertFrom-Json } | Format-Table operation,call_type,status
$after = Get-FileHash outputs/narration/shot_*.wav
Compare-Object $before $after -Property Path,Hash
```

Expect seven narration cache hits and one successful Shot 08 model call. The hash diff should show two rows for the single changed file (old and new hash). Report the observed result. A quota error is not evidence of regeneration.

**4:30–5:00** Play the changed line with `Invoke-Item outputs/narration/shot_08.wav`. Close with the audience-driven caption decision and show both final-film links. Stop by five minutes.
