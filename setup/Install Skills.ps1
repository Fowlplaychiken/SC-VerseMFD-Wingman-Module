#Requires -Version 5.1
[CmdletBinding()]
param([switch]$CheckOnly, [switch]$Quiet)
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version 2
$pin = '@SKILLS_HASH@'
$report = [System.Collections.Generic.List[string]]::new()

function Assert-KitDirectory([string]$Folder) {
    $entry = Get-Item -Force -LiteralPath $Folder
    if (!$entry.PSIsContainer -or ($entry.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
        throw 'A skill folder is a link or a file. Use the manual instructions in START HERE.'
    }
}

function Get-KitFiles([string]$Folder, [switch]$Installed) {
    Assert-KitDirectory $Folder
    foreach ($entry in Get-ChildItem -Force -LiteralPath $Folder) {
        if ($entry.Attributes -band [IO.FileAttributes]::ReparsePoint) {
            throw 'A skill contains a linked file or folder. Leave it in place and check the manual instructions.'
        }
        if ($entry.PSIsContainer) {
            if ($Installed -and $entry.Name -eq '__pycache__') { continue }
            Get-KitFiles $entry.FullName -Installed:$Installed
        } else {
            $entry
        }
    }
}

function Get-KitFingerprint([string]$Folder, [switch]$Installed) {
    $lines = [System.Collections.Generic.List[string]]::new()
    $alg = [Security.Cryptography.SHA256]::Create()
    try {
        foreach ($entry in Get-KitFiles $Folder -Installed:$Installed) {
            if ($entry.Length -gt 16777216 -or $lines.Count -ge 256) { return 'custom' }
            $relative = $entry.FullName.Substring($Folder.Length + 1).Replace('\', '/')
            if ($relative -match '[^\x20-\x7e]') { return 'custom' }
            $stream = $entry.OpenRead()
            try { $hash = [BitConverter]::ToString($alg.ComputeHash($stream)) }
            finally { $stream.Dispose() }
            $lines.Add($relative + [char]9 + $hash.Replace('-', '').ToLowerInvariant() + [char]10)
        }
        $lines.Sort([StringComparer]::Ordinal)
        $bytes = [Text.Encoding]::ASCII.GetBytes([string]::Concat($lines.ToArray()))
        return [BitConverter]::ToString($alg.ComputeHash($bytes)).Replace('-', '').ToLowerInvariant()
    } finally { $alg.Dispose() }
}

function Get-KitChild([string]$Parent, [string]$Leaf) {
    $full = [IO.Path]::GetFullPath((Join-Path $Parent $Leaf))
    if ([IO.Path]::GetDirectoryName($full) -ne $Parent -or [IO.Path]::GetFileName($full) -cne $Leaf) {
        throw 'Unexpected destination. Extract the complete ZIP to a new folder.'
    }
    return $full
}

function Find-KitSkills([string]$Root, [string[]]$Folders) {
    if (!(Test-Path -LiteralPath $Root)) { return }
    Assert-KitDirectory $Root
    foreach ($entry in Get-ChildItem -Force -Directory -LiteralPath $Root) {
        Assert-KitDirectory $entry.FullName
        # Also catch a release ZIP accidentally extracted one level too deep.
        foreach ($folder in @($entry.FullName) + @($Folders | ForEach-Object { Join-Path $entry.FullName $_ })) {
            if (!(Test-Path -LiteralPath $folder -PathType Container)) { continue }
            Assert-KitDirectory $folder
            $config = Join-Path $folder 'default_config.yaml'
            if (!(Test-Path -LiteralPath $config -PathType Leaf)) { continue }
            $file = Get-Item -Force -LiteralPath $config
            if (($file.Attributes -band [IO.FileAttributes]::ReparsePoint) -or $file.Length -gt 1048576) {
                throw 'A skill has an unusual configuration file. Check custom_skills before installing.'
            }
            $configText = [IO.File]::ReadAllText($config)
            if ($configText -match '(?m)^name:\s*["'']?([A-Za-z0-9_]+)["'']?\s*(?:#.*)?$') {
                [pscustomobject]@{ Identity = $Matches[1]; Folder = $folder }
            }
        }
    }
}

function Install-Kit {
    $manifest = Join-Path $PSScriptRoot 'skills.json'
    $algorithm = [Security.Cryptography.SHA256]::Create()
    try {
        $bytes = [IO.File]::ReadAllBytes($manifest)
        $digest = [BitConverter]::ToString($algorithm.ComputeHash($bytes)).Replace('-', '')
    } finally { $algorithm.Dispose() }
    if ($digest -ne $pin) {
        throw 'The setup files do not match. Extract the original ZIP again.'
    }
    $skills = [Text.Encoding]::ASCII.GetString($bytes) | ConvertFrom-Json
    if (!$env:APPDATA -or ![IO.Path]::IsPathRooted($env:APPDATA)) { throw 'Windows did not provide an app data folder.' }
    $vendor = Get-KitChild ([IO.Path]::GetFullPath($env:APPDATA).TrimEnd('\')) 'ShipBit'
    $app = Get-KitChild $vendor 'WingmanAI'
    if (!(Test-Path -LiteralPath $app -PathType Container)) {
        throw 'Open Wingman AI once on this PC, quit it completely, then run setup again.'
    }
    Assert-KitDirectory $vendor
    Assert-KitDirectory $app
    $dest = Get-KitChild $app 'custom_skills'
    $source = Get-KitChild $PSScriptRoot 'custom_skills'
    Assert-KitDirectory $source
    if ($PSScriptRoot.StartsWith($dest + '\', [StringComparison]::OrdinalIgnoreCase) -or
        $PSScriptRoot -eq $dest -or $source -eq $dest) {
        throw 'Extract the ZIP outside the Wingman folder before running setup.'
    }
    $known = @(Find-KitSkills $dest $skills.folder)
    $jobs = @()
    foreach ($skill in $skills) {
        $folder = $skill.folder
        $src = Get-KitChild $source $folder
        if ((Get-KitFingerprint $src) -ne $skill.fingerprint) {
            throw "Missing or changed files in $folder. Extract the complete ZIP, then try again."
        }
        $target = Get-KitChild $dest $folder
        $found = @($known | Where-Object { $_.Identity -eq $skill.id })
        if ($found.Count -gt 1 -or ($found.Count -eq 1 -and $found[0].Folder -ne $target)) {
            $report.Add("Skipped $folder. Check for a renamed, nested or duplicate copy in custom_skills.")
            continue
        }
        $prior = ''
        if (Test-Path -LiteralPath $target) {
            $prior = Get-KitFingerprint $target -Installed
            if ($prior -eq $skill.fingerprint) {
                $report.Add("Already installed  $folder $($skill.version)")
                continue
            }
            $old = @($skill.previous.PSObject.Properties | Where-Object { $_.Value -eq $prior })
            if ($old.Count -ne 1 -or $found.Count -ne 1) {
                $report.Add("Kept existing $folder. It may be newer or customized.")
                continue
            }
        }
        $jobs += [pscustomobject]@{ Skill = $skill; Target = $target; Source = $src; Prior = $prior }
    }
    if ($CheckOnly) {
        foreach ($job in $jobs) { $report.Add("Would install  $($job.Skill.folder) $($job.Skill.version)") }
        return
    }
    if (!$jobs.Count) { return }
    if (Get-Process -Name 'Wingman AI','WingmanAI','Wingman','WingmanCore','wingman-core','Wingman AI Core' -ErrorAction SilentlyContinue) {
        throw 'Quit Wingman AI, including its tray icon, and run setup again.'
    }
    if (!(Test-Path -LiteralPath $dest)) { [void][IO.Directory]::CreateDirectory($dest) }
    Assert-KitDirectory $dest
    # Stage outside custom_skills. Never merge releases, change profiles or remove unknown files.
    $work = Get-KitChild $app ('Skill setup ' + [guid]::NewGuid().ToString('N'))
    if (Test-Path -LiteralPath $work) { throw 'Staging folder already exists.' }
    [void][IO.Directory]::CreateDirectory($work)
    Assert-KitDirectory $work
    foreach ($job in $jobs) {
        $next = Get-KitChild $work $job.Skill.folder
        foreach ($file in Get-KitFiles $job.Source) {
            $out = [IO.Path]::GetFullPath((Join-Path $next $file.FullName.Substring($job.Source.Length + 1)))
            if (!$out.StartsWith($next + '\', [StringComparison]::OrdinalIgnoreCase)) { throw 'Unexpected package path.' }
            [void][IO.Directory]::CreateDirectory([IO.Path]::GetDirectoryName($out))
            [IO.File]::Copy($file.FullName, $out, $false)
        }
        if ((Get-KitFingerprint $next) -ne $job.Skill.fingerprint) { throw 'Staged copy did not match the ZIP.' }
    }
    $backup = $false
    foreach ($job in $jobs) {
        Assert-KitDirectory $work
        Assert-KitDirectory $dest
        $target = Get-KitChild $dest $job.Skill.folder
        $next = Get-KitChild $work $job.Skill.folder
        $old = Get-KitChild $work ($job.Skill.folder + '.previous')
        if ($job.Prior) {
            if ((Get-KitFingerprint $target -Installed) -ne $job.Prior) { throw 'A skill changed during setup. Close Wingman and check its folder.' }
            [IO.Directory]::Move($target, $old)
            $backup = $true
        }
        try {
            [IO.Directory]::Move($next, $target)
        } catch {
            if ($job.Prior -and !(Test-Path -LiteralPath $target)) { [IO.Directory]::Move($old, $target) }
            throw "Could not install $($job.Skill.folder). Check the Skill setup folder beside custom_skills."
        }
        $report.Add("Installed  $($job.Skill.folder) $($job.Skill.version)")
    }
    if ($backup) { $report.Add("Previous versions saved in $work") }
    else { [IO.Directory]::Delete($work, $false) } # empty, owned staging directory only
}

try {
    Install-Kit
    if (!$CheckOnly) {
        $report.Add('Next, open START HERE.html. In Wingman, enable Wingman Navigation and Tablet controls on one assistant.')
    }
} catch {
    $report.Add("Setup stopped. $($_.Exception.Message)")
    $failed = $true
}
$message = $report -join [Environment]::NewLine
Write-Output $message
if (!$Quiet) {
    Add-Type -AssemblyName System.Windows.Forms
    [void][Windows.Forms.MessageBox]::Show($message, 'Wingman skills for VerseMFD')
}
if (Test-Path variable:failed) { exit 1 }
