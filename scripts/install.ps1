# MCP Bridges - Universal Installer (Windows PowerShell)
# Copies the 8 creative, CAD & spatial MCP bridge skills into host skill roots on this machine.

param(
    [switch]$Antigravity,
    [switch]$Claude,
    [switch]$Grok,
    [switch]$Agents,
    [switch]$Codex,
    [switch]$All,
    [string]$Workspace = "",
    [string]$Target = ""
)

$ErrorActionPreference = "Stop"
$ScriptDir = Split-Path -Parent $PSScriptRoot
$SkillsSrc = Join-Path $ScriptDir "skills"

Write-Host "============================================================" -ForegroundColor Cyan
Write-Host "  * MCP Bridges (8 Skills) - Windows Installer" -ForegroundColor Cyan
Write-Host "============================================================" -ForegroundColor Cyan
Write-Host "Source: $SkillsSrc"

$installedPhysicalDirs = @{}

function Resolve-PhysicalPath([string]$PathToResolve) {
    $full = [System.IO.Path]::GetFullPath($PathToResolve)
    $parts = @()
    $curr = $full
    while (-not [string]::IsNullOrEmpty($curr)) {
        if (Test-Path -LiteralPath $curr) {
            $item = Get-Item -LiteralPath $curr -Force
            if (($item.Attributes -band [System.IO.FileAttributes]::ReparsePoint) -and $item.Target) {
                $targetVal = if ($item.Target -is [array]) { $item.Target[0] } else { $item.Target }
                if (-not [System.IO.Path]::IsPathRooted($targetVal)) {
                    $targetVal = Join-Path (Split-Path -Parent $curr) $targetVal
                }
                $curr = [System.IO.Path]::GetFullPath($targetVal)
                continue
            }
        }
        $parent = Split-Path -Parent $curr
        if ([string]::IsNullOrEmpty($parent) -or $parent -eq $curr) {
            $parts = ,$curr + $parts
            break
        }
        $leaf = Split-Path -Leaf $curr
        $parts = ,$leaf + $parts
        $curr = $parent
    }
    $resolved = $parts[0]
    for ($i = 1; $i -lt $parts.Count; $i++) {
        $resolved = Join-Path $resolved $parts[$i]
    }
    return [System.IO.Path]::GetFullPath($resolved).TrimEnd('\', '/').ToLowerInvariant()
}

function Install-Skills([string]$TargetDir, [string]$PlatformName) {
    if (-not (Test-Path -LiteralPath $TargetDir)) {
        New-Item -ItemType Directory -Path $TargetDir -Force | Out-Null
    }
    $physTarget = Resolve-PhysicalPath $TargetDir
    $physSrc = Resolve-PhysicalPath $SkillsSrc
    if ($physTarget -eq $physSrc) {
        Write-Host "`nSkipping $PlatformName ($TargetDir) - source and destination resolve to the same physical directory." -ForegroundColor DarkGray
        return
    }
    if ($installedPhysicalDirs.ContainsKey($physTarget)) {
        Write-Host "`nSkipping $PlatformName ($TargetDir) - physical directory already updated via $($installedPhysicalDirs[$physTarget])." -ForegroundColor DarkGray
        return
    }
    $installedPhysicalDirs[$physTarget] = $PlatformName

    Write-Host "`nInstalling into $PlatformName ($TargetDir)..." -ForegroundColor Yellow

    $dormantRoot = Join-Path (Split-Path -Parent $physTarget) "skills_dormant"
    Get-ChildItem -LiteralPath $SkillsSrc -Directory | ForEach-Object {
        $skillName = $_.Name
        $dest = Join-Path $TargetDir $skillName
        $dormantDir = Join-Path $dormantRoot $skillName

        if (-not (Test-Path -LiteralPath $dest) -and (Test-Path -LiteralPath $dormantDir)) {
            Write-Host "  [OK] Skipped /$skillName (intentionally dormant in skills_dormant/)" -ForegroundColor DarkGray
            return
        }

        if ((Test-Path -LiteralPath $dest) -and ((Resolve-PhysicalPath $_.FullName) -eq (Resolve-PhysicalPath $dest))) {
            Write-Host "  [OK] Skipped /$skillName (source == destination)" -ForegroundColor DarkGray
            return
        }

        if (Test-Path -LiteralPath $dest) {
            $destItem = Get-Item -LiteralPath $dest -Force
            if ($destItem.Attributes -band [System.IO.FileAttributes]::ReparsePoint) {
                cmd /c "rmdir `"$dest`"" 2>$null
            } else {
                Remove-Item -LiteralPath $dest -Recurse -Force
            }
            if (Test-Path -LiteralPath $dest) {
                throw "Failed to remove existing destination '$dest' before installing /$skillName."
            }
        }

        # Copy as real directory to prevent nested junction recursion limits
        Copy-Item -LiteralPath $_.FullName -Destination $dest -Recurse -Force
        Write-Host "  [OK] Installed /$skillName" -ForegroundColor Green
    }
}

$customTarget = if (-not [string]::IsNullOrEmpty($Target)) { $Target } elseif ($env:AGENT_SKILLS_DIR) { $env:AGENT_SKILLS_DIR } else { "" }
$noHostFlag = -not $All.IsPresent -and -not $Antigravity.IsPresent -and -not $Claude.IsPresent -and -not $Grok.IsPresent -and -not $Agents.IsPresent -and -not $Codex.IsPresent -and [string]::IsNullOrEmpty($Workspace) -and [string]::IsNullOrEmpty($customTarget)

if (-not [string]::IsNullOrEmpty($customTarget)) {
    Install-Skills $customTarget "Custom Agent Target ($customTarget)"
}

# 1. Google Antigravity
$geminiDir = Join-Path $env:USERPROFILE ".gemini\config\skills"
if ($Antigravity.IsPresent -or $All.IsPresent -or ($noHostFlag -and (Test-Path -LiteralPath (Join-Path $env:USERPROFILE ".gemini")))) {
    Install-Skills $geminiDir "Gemini / Antigravity"
}

# 2. Claude Code
$claudeDir = Join-Path $env:USERPROFILE ".claude\skills"
if ($Claude.IsPresent -or $All.IsPresent -or ($noHostFlag -and (Test-Path -LiteralPath (Join-Path $env:USERPROFILE ".claude")))) {
    Install-Skills $claudeDir "Claude Code"
}

# 3. Grok
$grokHome = if ($env:GROK_HOME) { $env:GROK_HOME } else { Join-Path $env:USERPROFILE ".grok" }
$grokDir = Join-Path $grokHome "skills"
if ($Grok.IsPresent -or $All.IsPresent -or ($noHostFlag -and (Test-Path -LiteralPath $grokHome))) {
    Install-Skills $grokDir "Grok"
}

# 4. Universal ~/.agents/skills & ~/.codex/skills (avoid duplicating ~/.agents/skills into ~/.codex/skills)
$agentsDir = Join-Path $env:USERPROFILE ".agents\skills"
if ($Agents.IsPresent -or $All.IsPresent -or ($noHostFlag -and (Test-Path -LiteralPath (Join-Path $env:USERPROFILE ".agents")))) {
    Install-Skills $agentsDir "Universal .agents (Cursor / Codex / Windsurf / Local LLM Agents)"
}
$codexDir = Join-Path $env:USERPROFILE ".codex\skills"
$hasAgents = (Test-Path -LiteralPath (Join-Path $env:USERPROFILE ".agents")) -or $Agents.IsPresent -or $All.IsPresent
if ($Codex.IsPresent -or (-not $hasAgents -and $noHostFlag -and (Test-Path -LiteralPath (Join-Path $env:USERPROFILE ".codex")))) {
    Install-Skills $codexDir "Codex (.codex)"
}

# 5. Auto-discover ~/.*/skills and ~/.*/config/skills (skip .codex unless explicit)
if ($All.IsPresent -or $noHostFlag) {
    Get-ChildItem -LiteralPath $env:USERPROFILE -Directory -Force -ErrorAction SilentlyContinue | Where-Object { $_.Name.StartsWith(".") } | ForEach-Object {
        if ($_.Name -eq ".codex" -and -not $Codex.IsPresent) { return }
        foreach ($sub in @("skills", "config\skills")) {
            $cand = Join-Path $_.FullName $sub
            if (Test-Path -LiteralPath $cand) {
                $physCand = Resolve-PhysicalPath $cand
                if (-not $installedPhysicalDirs.ContainsKey($physCand)) {
                    Install-Skills $cand "Auto-Discovered Agent ($($_.Name)/$($sub.Replace('\', '/')))"
                }
            }
        }
    }
}

# 6. Workspace
if (-not [string]::IsNullOrEmpty($Workspace) -and (Test-Path -LiteralPath $Workspace)) {
    $wsTarget = Join-Path $Workspace ".agents\skills"
    Install-Skills $wsTarget "Workspace .agents ($Workspace)"
    $wsClaude = Join-Path $Workspace ".claude\skills"
    if ((Test-Path -LiteralPath (Join-Path $Workspace ".claude")) -or $Claude.IsPresent -or $All.IsPresent) {
        Install-Skills $wsClaude "Workspace .claude ($Workspace)"
    }
    $wsGrok = Join-Path $Workspace ".grok\skills"
    if ((Test-Path -LiteralPath (Join-Path $Workspace ".grok")) -or $Grok.IsPresent) {
        Install-Skills $wsGrok "Workspace .grok ($Workspace)"
    }
}

Write-Host "`n============================================================" -ForegroundColor Cyan
Write-Host "  [OK] Installation Complete! All 8 skills ready to trigger." -ForegroundColor Green
Write-Host "============================================================" -ForegroundColor Cyan
