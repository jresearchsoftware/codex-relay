param(
    [Parameter(Mandatory)][string]$Vibe,
    [Parameter(Mandatory)][string]$ExpectedVibeSha256,
    [Parameter(Mandatory)][string]$ExportArchive,
    [Parameter(Mandatory)][string]$ExpectedArchiveSha256,
    [Parameter(Mandatory)][string]$SourceRevision,
    [Parameter(Mandatory)][string]$ExpectedHelperSha256
)
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest

# Only disposable child-process settings change. No current client/dispatcher is touched.
$taskRoot = Join-Path ([IO.Path]::GetTempPath()) ('notification-dispatcher-' + [guid]::NewGuid().ToString('N'))
[void][IO.Directory]::CreateDirectory($taskRoot)
$calls = [Collections.Generic.List[object]]::new()
function Check([bool]$Condition, [string]$Message) { if (-not $Condition) { throw $Message } }
function Inside([string]$Path) {
    $candidatePath = [IO.Path]::GetFullPath($Path)
    $prefix = [IO.Path]::GetFullPath($taskRoot) + [IO.Path]::DirectorySeparatorChar
    return $candidatePath.StartsWith($prefix, [StringComparison]::OrdinalIgnoreCase)
}
function Hash([string]$Path) { return (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToLowerInvariant() }

try {
    $Vibe = (Resolve-Path -LiteralPath $Vibe).Path
    $ExportArchive = (Resolve-Path -LiteralPath $ExportArchive).Path
    Check ((Hash $Vibe) -eq $ExpectedVibeSha256.ToLowerInvariant()) 'VibeVM asset hash mismatch'
    Check ((Hash $ExportArchive) -eq $ExpectedArchiveSha256.ToLowerInvariant()) 'Export archive hash mismatch'
    Check ($SourceRevision -cmatch '^[0-9a-f]{40}$') 'Expected full source revision'
    $registry = Join-Path $taskRoot 'registry'
    $packageRoot = Join-Path $registry 'org.jresearch.ai/notification-dispatcher/v1.0.0'
    [void][IO.Directory]::CreateDirectory($packageRoot)
    $zip = [IO.Compression.ZipFile]::OpenRead($ExportArchive)
    try {
        foreach ($entry in $zip.Entries) {
            Check ($entry.FullName -notmatch '(^[\\/]|^[A-Za-z]:|(^|[\\/])\.\.([\\/]|$))') 'Unsafe archive path'
            Check ((($entry.ExternalAttributes -shr 16) -band 0xF000) -ne 0xA000) 'Archive symlink refused'
            Check (Inside (Join-Path $packageRoot $entry.FullName)) 'Archive escapes isolated root'
        }
    } finally { $zip.Dispose() }
    [IO.Compression.ZipFile]::ExtractToDirectory($ExportArchive, $packageRoot)
    $receipt = Get-Content -LiteralPath (Join-Path $packageRoot 'DISTRIBUTION.json') -Raw | ConvertFrom-Json
    Check ($receipt.package -ceq 'org.jresearch.ai/notification-dispatcher') 'Wrong package'
    Check ($receipt.version -ceq '1.0.0') 'Wrong version'
    Check ($receipt.source_revision -ceq $SourceRevision) 'Wrong source revision'
    $expectedNames = @($receipt.sha256.PSObject.Properties.Name) + 'DISTRIBUTION.json'
    $actualNames = @(Get-ChildItem -LiteralPath $packageRoot -File -Recurse | ForEach-Object {
        [IO.Path]::GetRelativePath($packageRoot, $_.FullName).Replace('\', '/')
    })
    Check (@(Compare-Object ($expectedNames | Sort-Object) ($actualNames | Sort-Object)).Count -eq 0) 'Export inventory mismatch'
    foreach ($property in $receipt.sha256.PSObject.Properties) {
        Check ((Hash (Join-Path $packageRoot $property.Name)) -ceq $property.Value) 'Export payload hash mismatch'
    }
    $consumer = Join-Path $taskRoot 'consumer'
    $taskUserHome = Join-Path $taskRoot 'home'
    $settings = Join-Path $taskRoot 'settings'
    foreach ($directory in @($consumer, $taskUserHome, $settings)) { [void][IO.Directory]::CreateDirectory($directory) }
    $gitConfig = Join-Path $taskRoot 'gitconfig'
    [IO.File]::WriteAllText($gitConfig, '')
    $registryUri = ([Uri]::new($registry + [IO.Path]::DirectorySeparatorChar)).AbsoluteUri
    $registryLiteral = ConvertTo-Json -InputObject $registryUri -Compress
    $manifest = @"
[project]
name = "notification-windows-fixture"
version = "0.0.0"
[requires.packages]
"org.jresearch.ai/notification-dispatcher" = "=1.0.0"
[[registry]]
name = "reviewed-fixture"
url = $registryLiteral
auth = "none"
"@
    [IO.File]::WriteAllText((Join-Path $consumer 'vibe.toml'), $manifest, [Text.UTF8Encoding]::new($false))
    function InvokeVibe([string[]]$Arguments) {
        $start = [Diagnostics.ProcessStartInfo]::new()
        $start.FileName = $Vibe
        $start.WorkingDirectory = $consumer
        $start.UseShellExecute = $false
        $start.RedirectStandardOutput = $true
        $start.RedirectStandardError = $true
        $start.Environment.Clear()
        foreach ($name in @('PATH','SystemRoot','WINDIR','COMSPEC','PATHEXT')) {
            $value = [Environment]::GetEnvironmentVariable($name)
            if ($value) { $start.Environment[$name] = $value }
        }
        foreach ($pair in @{
            HOME = $taskUserHome; USERPROFILE = $taskUserHome; CODEX_HOME = (Join-Path $taskUserHome '.codex')
            APPDATA = (Join-Path $taskUserHome 'AppData/Roaming'); LOCALAPPDATA = (Join-Path $taskUserHome 'AppData/Local')
            TEMP = $taskRoot; TMP = $taskRoot; TMPDIR = $taskRoot
            XDG_CONFIG_HOME = (Join-Path $taskUserHome '.config'); XDG_CACHE_HOME = (Join-Path $taskUserHome '.cache')
            VIBE_SETTINGS = $settings; VIBEVM_USER_CONFIG = (Join-Path $settings 'settings.toml')
            VIBE_NO_DEFAULT_REGISTRY = '1'; GIT_CONFIG_GLOBAL = $gitConfig; GIT_CONFIG_NOSYSTEM = '1'
        }.GetEnumerator()) { $start.Environment[$pair.Key] = $pair.Value }
        foreach ($argument in $Arguments) { [void]$start.ArgumentList.Add($argument) }
        $process = [Diagnostics.Process]::Start($start)
        $stdoutTask = $process.StandardOutput.ReadToEndAsync()
        $stderrTask = $process.StandardError.ReadToEndAsync()
        $process.WaitForExit()
        $stdout = $stdoutTask.GetAwaiter().GetResult()
        $stderr = $stderrTask.GetAwaiter().GetResult()
        $calls.Add(@{arguments=$Arguments; exit=$process.ExitCode})
        Check ($process.ExitCode -eq 0) ("Vibe command failed: " + ($Arguments -join ' ') + "`n" + $stderr + $stdout)
        return $stdout
    }
    $version = (InvokeVibe @('--version')).Trim()
    Check ($version -ceq 'vibe 1.0.12') 'Wrong development tool version'
    $null = InvokeVibe @('--offline','--json','install','--no-default-registry','--assume-yes')
    $listed = InvokeVibe @('--offline','--json','skill','list') | ConvertFrom-Json
    Check ($listed.count -eq 1 -and $listed.skills[0].package -ceq $receipt.package) 'Wrong selected Skill provider'
    $install = @('--offline','--json','skill','install','--skill','notification-dispatcher','--agent','codex','--scope')
    # Read the actual user target before any user projection; never trust a HOME assumption.
    $plan = InvokeVibe ($install + @('both','--dry-run','--yes')) | ConvertFrom-Json
    foreach ($row in $plan.results) { Check (Inside $row.path) 'Native target is outside disposable isolation; no projection applied' }
    $projected = InvokeVibe ($install + @('both','--yes')) | ConvertFrom-Json
    $locations = @{}
    foreach ($row in $projected.results) {
        Check (Inside $row.path) 'Unexpected target'
        $skillPath = Join-Path $row.path 'SKILL.md'
        $helperPath = Join-Path $row.path 'scripts/dispatcher.js'
        Check ((Hash $helperPath) -ceq $ExpectedHelperSha256.ToLowerInvariant()) 'Selected helper changed'
        Check ((Get-Content -LiteralPath $skillPath -Raw).Contains($ExpectedHelperSha256.ToUpperInvariant())) 'Skill digest anchor mismatch'
        # This is the Skill loader's exact PowerShell hash/read boundary, with the selected sibling only.
        $loadedCode = Get-Content -LiteralPath $helperPath -Raw
        Check ($loadedCode.Contains('return {discover,command,run,next,beginSend,settleSend}')) 'Wrong helper loaded'
        $locations[$row.scope] = $skillPath
    }
    $repeated = InvokeVibe ($install + @('both','--yes')) | ConvertFrom-Json
    Check (@($repeated.results | Where-Object status -ne 'unchanged').Count -eq 0) 'Repeat projection changed bytes'
    @{
        result = 'PASS'; source_revision = $SourceRevision; version = '1.0.0'; protocol = 1
        export_payload_sha256 = $receipt.payload_sha256; archive_sha256 = $ExpectedArchiveSha256.ToLowerInvariant()
        vibe_version = $version; vibe_sha256 = $ExpectedVibeSha256.ToLowerInvariant()
        helper_sha256 = $ExpectedHelperSha256.ToLowerInvariant(); calls = $calls
        fixture_root = $taskRoot; selected_skill_paths = $locations
        limitation = 'Projection and PowerShell loader only; Desktop discovery and a fresh authorized callback need separate evidence.'
    } | ConvertTo-Json -Depth 10
} catch {
    @{result='FAIL'; fixture_root=$taskRoot; error=$_.Exception.Message; calls=$calls} | ConvertTo-Json -Depth 10
    exit 1
}
