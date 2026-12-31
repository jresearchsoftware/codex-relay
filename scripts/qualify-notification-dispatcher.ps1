param(
    [Parameter(Mandatory)][string]$Vibe,
    [Parameter(Mandatory)][string]$ExpectedVibeSha256,
    [Parameter(Mandatory)][string]$ExportArchive,
    [Parameter(Mandatory)][string]$ExpectedArchiveSha256,
    [Parameter(Mandatory)][string]$SourceRevision,
    [Parameter(Mandatory)][string]$ExpectedHelperSha256,
    [Parameter(Mandatory)][string]$ExpectedSessionSha256,
    [ValidateSet('both', 'split')][string]$ProofMode = 'both',
    [ValidateSet('both', 'project')][string]$PreviewScope = 'both',
    [string]$UserProjectionArchive,
    [string]$ExpectedUserProjectionSha256,
    [string]$DevelopmentPin = (Join-Path $PSScriptRoot '../toolchain/vibevm-development.json')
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
function ExpandCheckedArchive([string]$Archive, [string]$Destination) {
    $zip = [IO.Compression.ZipFile]::OpenRead($Archive)
    try {
        foreach ($entry in $zip.Entries) {
            Check ($entry.FullName -notmatch '(^[\\/]|^[A-Za-z]:|(^|[\\/])\.\.([\\/]|$))') 'Unsafe archive path'
            Check ((($entry.ExternalAttributes -shr 16) -band 0xF000) -ne 0xA000) 'Archive symlink refused'
            Check (Inside (Join-Path $Destination $entry.FullName)) 'Archive escapes isolated root'
        }
    } finally { $zip.Dispose() }
    [IO.Compression.ZipFile]::ExtractToDirectory($Archive, $Destination)
}
function CheckInventory([string]$Directory, [string[]]$Expected) {
    $actual = @(Get-ChildItem -LiteralPath $Directory -File -Recurse | ForEach-Object {
        [IO.Path]::GetRelativePath($Directory, $_.FullName).Replace('\', '/')
    })
    Check (@(Compare-Object ($Expected | Sort-Object) ($actual | Sort-Object)).Count -eq 0) 'Archive/projection inventory mismatch'
}

try {
    $pin = Get-Content -LiteralPath $DevelopmentPin -Raw | ConvertFrom-Json
    Check ($ProofMode -eq 'split' -or $PreviewScope -eq 'both') 'Project-only preview requires split proof'
    $Vibe = (Resolve-Path -LiteralPath $Vibe).Path
    $ExportArchive = (Resolve-Path -LiteralPath $ExportArchive).Path
    Check ((Hash $Vibe) -eq $ExpectedVibeSha256.ToLowerInvariant()) 'VibeVM asset hash mismatch'
    Check ((Hash $ExportArchive) -eq $ExpectedArchiveSha256.ToLowerInvariant()) 'Export archive hash mismatch'
    Check ($SourceRevision -cmatch '^[0-9a-f]{40}$') 'Expected full source revision'
    $registry = Join-Path $taskRoot 'registry'
    $packageRoot = Join-Path $registry 'org.jresearch.ai/notification-dispatcher/v2.0.0'
    [void][IO.Directory]::CreateDirectory([IO.Path]::GetDirectoryName($packageRoot))
    ExpandCheckedArchive $ExportArchive $packageRoot
    $receipt = Get-Content -LiteralPath (Join-Path $packageRoot 'DISTRIBUTION.json') -Raw | ConvertFrom-Json
    Check ($receipt.package -ceq 'org.jresearch.ai/notification-dispatcher') 'Wrong package'
    Check ($receipt.version -ceq '2.0.0') 'Wrong version'
    Check ($receipt.source_revision -ceq $SourceRevision) 'Wrong source revision'
    $expectedNames = @($receipt.sha256.PSObject.Properties.Name) + 'DISTRIBUTION.json'
    CheckInventory $packageRoot $expectedNames
    foreach ($property in $receipt.sha256.PSObject.Properties) {
        Check ((Hash (Join-Path $packageRoot $property.Name)) -ceq $property.Value) 'Export payload hash mismatch'
    }
    $skillProperties = @($receipt.sha256.PSObject.Properties | Where-Object Name -like 'skill/*')
    $skillNames = @($skillProperties | ForEach-Object { $_.Name.Substring(6) })
    $copiedUser = $null
    $userProvenance = $null
    $userProvenanceHash = $null
    if ($ProofMode -eq 'split') {
        Check (-not [string]::IsNullOrWhiteSpace($UserProjectionArchive) -and -not [string]::IsNullOrWhiteSpace($ExpectedUserProjectionSha256)) 'Split proof needs the verified Linux USER projection archive and hash'
        $UserProjectionArchive = (Resolve-Path -LiteralPath $UserProjectionArchive).Path
        Check ((Hash $UserProjectionArchive) -ceq $ExpectedUserProjectionSha256.ToLowerInvariant()) 'USER projection archive hash mismatch'
        $copiedUser = Join-Path $taskRoot 'transported-user'
        ExpandCheckedArchive $UserProjectionArchive $copiedUser
        CheckInventory $copiedUser (@($skillProperties.Name) + 'PROJECTION.json')
        $provenancePath = Join-Path $copiedUser 'PROJECTION.json'
        $userProvenanceHash = Hash $provenancePath
        $userProvenance = Get-Content -LiteralPath $provenancePath -Raw | ConvertFrom-Json
        Check ($userProvenance.schema -eq 1 -and $userProvenance.kind -ceq 'native-user-projection-copy') 'Wrong USER projection provenance'
        Check ($userProvenance.package -ceq $receipt.package -and $userProvenance.version -ceq $receipt.version) 'USER projection package mismatch'
        Check ($userProvenance.source_revision -ceq $SourceRevision -and $userProvenance.export_payload_sha256 -ceq $receipt.payload_sha256) 'USER projection source/export mismatch'
        Check ($userProvenance.scope -ceq 'user' -and $userProvenance.repeat_status -ceq 'unchanged') 'Missing native USER install/repeat evidence'
        Check ($userProvenance.tool.version -ceq $pin.version -and $userProvenance.tool.platform -ceq 'linux-x86_64-musl' -and
            $userProvenance.tool.sha256 -ceq $pin.linux_x86_64_musl_binary.sha256) 'Wrong USER projection tool evidence'
        Check ($userProvenance.helper_sha256 -ceq $ExpectedHelperSha256.ToLowerInvariant()) 'USER projection helper mismatch'
        Check ($userProvenance.session_sha256 -ceq $ExpectedSessionSha256.ToLowerInvariant()) 'USER projection session mismatch'
        Check ($userProvenance.skill_sha256 -ceq $receipt.sha256.'skill/SKILL.md') 'USER projection Skill mismatch'
        Check (@(Compare-Object ($skillNames | Sort-Object) (@($userProvenance.sha256.PSObject.Properties.Name) | Sort-Object)).Count -eq 0) 'USER projection receipt inventory mismatch'
        foreach ($property in $skillProperties) {
            $relative = $property.Name.Substring(6)
            Check ($userProvenance.sha256.$relative -ceq $property.Value) 'USER projection bytes differ from selected export'
            Check ((Hash (Join-Path $copiedUser $property.Name)) -ceq $property.Value) 'Transported USER projection changed'
        }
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
"org.jresearch.ai/notification-dispatcher" = "=2.0.0"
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
    Check ($version -ceq ('vibe ' + $pin.version)) 'Wrong development tool version'
    $null = InvokeVibe @('--offline','--json','install','--no-default-registry','--assume-yes')
    $listed = InvokeVibe @('--offline','--json','skill','list') | ConvertFrom-Json
    Check ($listed.count -eq 1 -and $listed.skills[0].package -ceq $receipt.package) 'Wrong selected Skill provider'
    $install = @('--offline','--json','skill','install','--skill','notification-dispatcher','--agent','codex','--scope')
    # Explicit project-only split never asks Vibe to inspect the live USER target.
    # The default both-scope preview still preserves native conflict refusal.
    $plan = InvokeVibe ($install + @($PreviewScope,'--dry-run','--yes')) | ConvertFrom-Json
    Check (@($plan.results).Count -eq $(if ($PreviewScope -eq 'both') { 2 } else { 1 })) 'Wrong native preview count'
    $projectPlan = @($plan.results | Where-Object scope -eq 'project')
    $userPlan = @($plan.results | Where-Object scope -eq 'user')
    Check ($projectPlan.Count -eq 1 -and $userPlan.Count -eq $(if ($PreviewScope -eq 'both') { 1 } else { 0 })) 'Wrong native scope previews'
    $userDryRunPath = if ($PreviewScope -eq 'both') { $userPlan[0].path } else { $null }
    Check (Inside $projectPlan[0].path) 'Project target escapes disposable isolation; no projection applied'
    $applyScope = 'project'
    if ($ProofMode -eq 'both') {
        foreach ($row in $plan.results) { Check (Inside $row.path) 'Native target is outside disposable isolation; no projection applied' }
        $applyScope = 'both'
    }
    $projected = InvokeVibe ($install + @($applyScope,'--yes')) | ConvertFrom-Json
    Check (@($projected.results).Count -eq $(if ($ProofMode -eq 'both') { 2 } else { 1 })) 'Missing actual native projection'
    $locations = @{}
    foreach ($row in $projected.results) {
        Check (Inside $row.path) 'Unexpected target'
        CheckInventory $row.path $skillNames
        foreach ($property in $skillProperties) {
            Check ((Hash (Join-Path $row.path $property.Name.Substring(6))) -ceq $property.Value) 'Selected projection bytes changed'
        }
        $skillPath = Join-Path $row.path 'SKILL.md'
        $helperPath = Join-Path $row.path 'scripts/dispatcher.js'
        $sessionPath = Join-Path $row.path 'scripts/session.js'
        Check ((Hash $helperPath) -ceq $ExpectedHelperSha256.ToLowerInvariant()) 'Selected helper changed'
        Check ((Hash $sessionPath) -ceq $ExpectedSessionSha256.ToLowerInvariant()) 'Selected session changed'
        Check ((Get-Content -LiteralPath $skillPath -Raw).Contains($ExpectedHelperSha256.ToUpperInvariant()) -and (Get-Content -LiteralPath $skillPath -Raw).Contains($ExpectedSessionSha256.ToUpperInvariant())) 'Skill runtime digest anchor mismatch'
        # This is the Skill loader's exact PowerShell hash/read boundary, with the selected sibling only.
        $loadedCode = Get-Content -LiteralPath $helperPath -Raw
        Check ($loadedCode.Contains('return {discover,readInbox,subscribe,cancel,snapshot,reject,beginReply,settleReply,ackInbox,run,pump,next,beginSend,settleSend}')) 'Wrong helper loaded'
        $loadedSession = Get-Content -LiteralPath $sessionPath -Raw
        Check ($loadedSession.Contains('return {bind,subscribe,cancel,snapshot,reject,inbox,reconcile,deliveries,deliver,settle,pause,observe,discover:nd.discover}')) 'Wrong session loaded'
        $locations[$row.scope] = $skillPath
    }
    if ($ProofMode -eq 'split') {
        $selectedUser = Join-Path $copiedUser 'skill'
        $locations['user'] = Join-Path $selectedUser 'SKILL.md'
        Check ((Hash (Join-Path $selectedUser 'scripts/dispatcher.js')) -ceq $ExpectedHelperSha256.ToLowerInvariant()) 'Transported selected helper changed'
        Check ((Hash (Join-Path $selectedUser 'scripts/session.js')) -ceq $ExpectedSessionSha256.ToLowerInvariant()) 'Transported selected session changed'
        $loadedCode = Get-Content -LiteralPath (Join-Path $selectedUser 'scripts/dispatcher.js') -Raw
        Check ($loadedCode.Contains('return {discover,readInbox,subscribe,cancel,snapshot,reject,beginReply,settleReply,ackInbox,run,pump,next,beginSend,settleSend}')) 'Wrong transported helper loaded'
        $loadedSession = Get-Content -LiteralPath (Join-Path $selectedUser 'scripts/session.js') -Raw
        Check ($loadedSession.Contains('return {bind,subscribe,cancel,snapshot,reject,inbox,reconcile,deliveries,deliver,settle,pause,observe,discover:nd.discover}')) 'Wrong transported session loaded'
    }
    $repeated = InvokeVibe ($install + @($applyScope,'--yes')) | ConvertFrom-Json
    Check (@($repeated.results | Where-Object status -ne 'unchanged').Count -eq 0) 'Repeat projection changed bytes'
    @{
        result = 'PASS'; source_revision = $SourceRevision; version = '2.0.0'; protocol = 1
        probe_os = [Runtime.InteropServices.RuntimeInformation]::OSDescription
        export_payload_sha256 = $receipt.payload_sha256; archive_sha256 = $ExpectedArchiveSha256.ToLowerInvariant()
        vibe_version = $version; vibe_sha256 = $ExpectedVibeSha256.ToLowerInvariant()
        helper_sha256 = $ExpectedHelperSha256.ToLowerInvariant(); session_sha256 = $ExpectedSessionSha256.ToLowerInvariant()
        skill_sha256 = $receipt.sha256.'skill/SKILL.md'; calls = $calls
        fixture_root = $taskRoot; selected_skill_paths = $locations
        proof_mode = $ProofMode; native_preview_scope = $PreviewScope
        native_user_preview_performed = ($PreviewScope -eq 'both')
        native_windows_user_preview_performed = ($IsWindows -and $PreviewScope -eq 'both')
        native_user_dry_run_path = $userDryRunPath
        native_user_write_performed = ($ProofMode -eq 'both')
        native_windows_user_write_performed = ($IsWindows -and $ProofMode -eq 'both')
        user_projection_archive_sha256 = $ExpectedUserProjectionSha256
        user_projection_provenance_sha256 = $userProvenanceHash
        user_projection_provenance = $userProvenance
        limitation = $(if ($ProofMode -eq 'split') {
            if ($PreviewScope -eq 'project') {
                'Native USER preview/write not performed by this probe. Native project preview/write/repeat on the reported OS plus transported verified Linux USER bytes; Windows Desktop execution/callback needs separate evidence.'
            } else {
                'Native USER write not performed by this probe. Native preview/project proof on the reported OS plus transported verified Linux USER bytes; Windows Desktop execution/callback needs separate evidence.'
            }
        } else { 'Native projection on the reported OS and PowerShell loader only; Desktop discovery and callback need separate evidence.' })
    } | ConvertTo-Json -Depth 10
} catch {
    @{result='FAIL'; fixture_root=$taskRoot; error=$_.Exception.Message; calls=$calls} | ConvertTo-Json -Depth 10
    exit 1
}
