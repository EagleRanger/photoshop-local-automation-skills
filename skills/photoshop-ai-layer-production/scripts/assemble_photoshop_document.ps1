param(
    [Parameter(Mandatory = $true)]
    [string]$JobJson,
    [switch]$CheckOnly,
    [scriptblock]$SubmitToGuard
)

$ErrorActionPreference = 'Stop'
$jobFile = Get-Item -LiteralPath $JobJson
$jobBytes = [IO.File]::ReadAllBytes($jobFile.FullName)
$sha = [Security.Cryptography.SHA256]::Create()
try { $jobSha = [BitConverter]::ToString($sha.ComputeHash($jobBytes)).Replace('-','') } finally { $sha.Dispose() }
$job = [Text.Encoding]::UTF8.GetString($jobBytes).TrimStart([char]0xFEFF) | ConvertFrom-Json
if ($job.schema -ne 'photoshop_ai_layer_job_v1') { throw "Unexpected job schema: $($job.schema)" }
if ($job.layers -isnot [array] -or $job.groups -isnot [array] -or !$job.groups.Count -or
    ($job.PSObject.Properties['reference_visible'] -and $job.reference_visible -isnot [bool])) {
    throw 'Asset check: invalid group/layer lists or reference visibility'
}
$groupNames=@{}
foreach($group in $job.groups) {
    if ($group -isnot [string] -or [string]::IsNullOrWhiteSpace($group) -or $groupNames.ContainsKey($group)) {
        throw 'Asset check: invalid or repeated group'
    }
    $groupNames[$group]=$true
}
$source = Get-Item -LiteralPath $job.source_image
$output = [IO.Path]::GetFullPath([string]$job.output_document)
$extension = [IO.Path]::GetExtension($output).ToLowerInvariant()
if ($extension -notin @('.psd', '.psb')) { throw 'Output must be .psd or .psb.' }
if (Test-Path -LiteralPath $output) { throw "Refusing to overwrite existing output: $output" }
$receiptPath = "$output.receipt.json"
if (Test-Path -LiteralPath $receiptPath) { throw "Refusing to overwrite existing receipt: $receiptPath" }
$sourceHashBefore = (Get-FileHash -LiteralPath $source.FullName -Algorithm SHA256).Hash
$expected = @{}
$inventoryHash = $null
if ($job.asset_receipt) {
    if (!(Test-Path -LiteralPath $job.asset_receipt -PathType Leaf)) { throw 'Asset check: missing restore receipt' }
    $inventoryBytes = [IO.File]::ReadAllBytes($job.asset_receipt)
    $inventoryHash = [Convert]::ToHexString([Security.Cryptography.SHA256]::HashData($inventoryBytes))
    $assets = [Text.Encoding]::UTF8.GetString($inventoryBytes).TrimStart([char]0xFEFF) | ConvertFrom-Json
    if ($assets.schema -ne 'original_size_layer_receipt_v1' -or $assets.source_sha256 -isnot [string] -or
        $assets.source_sha256 -ne $sourceHashBefore) {
        throw 'Asset check: invalid restore receipt or different source'
    }
    foreach ($row in $assets.outputs) {
        if ($expected.ContainsKey([string]$row.name)) { throw 'Asset check: duplicate receipt entry' }
        $expected[[string]$row.name] = [string]$row.sha256
    }
    $expectedCount = $expected.Count
} else {
    # Externally prepared assets: use the frozen plan, not the current file count.
    if ($job.source_sha256 -isnot [string] -or $job.source_sha256 -ne $sourceHashBefore) { throw 'Asset check: unverified manual source' }
    if ($job.expected_layer_count -isnot [long] -and $job.expected_layer_count -isnot [int]) {
        throw 'Asset check: expected_layer_count must be an integer'
    }
    $expectedCount = [int]$job.expected_layer_count
}
if ($expectedCount -lt 1 -or $expectedCount -ne $job.layers.Count) { throw 'Asset check: incomplete layer set' }
$boundAssets = [ordered]@{}
$seenNames = @{}
$seenFiles = @{}
foreach ($layer in $job.layers) {
    if ($layer.PSObject.Properties['visible'] -and $layer.visible -isnot [bool]) {
        throw 'Asset check: invalid visibility'
    }
    $item = Get-Item -LiteralPath $layer.file
    if ([string]::IsNullOrWhiteSpace($layer.name) -or $seenNames.ContainsKey([string]$layer.name) -or
        $seenFiles.ContainsKey($item.FullName) -or $item.FullName -eq $source.FullName -or
        !$layer.group -or $job.groups -cnotcontains $layer.group) { throw "Asset check: invalid layer, file or group: $($layer.name)" }
    $wanted = if ($job.asset_receipt) { $expected[[string]$layer.name] } else { $layer.sha256 }
    if ($wanted -isnot [string] -or $wanted -notmatch '^[0-9a-f]{64}$' -or
        (Get-FileHash -LiteralPath $item.FullName -Algorithm SHA256).Hash -ne $wanted) {
        throw "Asset check: missing or changed layer: $($layer.name)"
    }
    $boundAssets[[string]$layer.name] = $wanted
    $seenFiles[$item.FullName] = $true
    $seenNames[[string]$layer.name] = $true
    $layer.file = $item.FullName
}
if ($CheckOnly) {
    [pscustomobject]@{status='assets_checked_offline';layer_count=$expectedCount;source_sha256=$sourceHashBefore} | ConvertTo-Json -Compress
    return
}

if (!$SubmitToGuard -or !$MyInvocation.ScriptName -or
    (Split-Path $MyInvocation.ScriptName -Leaf) -ne 'assemble_layered_psb.ps1' -or
    $SubmitToGuard.File -ne $MyInvocation.ScriptName) {
    throw 'PS not_sent: assembly needs the existing guarded project writer; no COM fallback'
}
if (!(Test-Path -LiteralPath (Split-Path -Parent $output) -PathType Container)) {
    throw 'PS not_sent: provide an existing authorised output directory'
}

$job.source_image = $source.FullName
$job.output_document = $output
$jobCompact = $job | ConvertTo-Json -Depth 12 -Compress
$jsx = @"
(function () {
    app.displayDialogs = DialogModes.NO;
    if (app.documents.length !== 1 || !app.activeDocument.saved) throw new Error('Unexpected document count or unsaved edits.');
    var job = $jobCompact;
    var doc = app.activeDocument;
    var actual = '';
    try { actual = doc.fullName.fsName; } catch (ignored) {}
    if (actual.toLowerCase() !== job.source_image.toLowerCase()) {
        throw new Error('Active document mismatch. Expected ' + job.source_image + ', got ' + actual);
    }
    if (doc.layers.length !== 1 || doc.layers[0].typename !== 'ArtLayer') {
        throw new Error('The source must be a flat raster document with exactly one root art layer.');
    }
    var width = Math.round(doc.width.as('px'));
    var height = Math.round(doc.height.as('px'));
    var reference = doc.layers[0];
    reference.name = job.reference_layer_name || '原图参考_锁定';
    reference.visible = job.reference_visible === true;
    try { reference.allLocked = true; } catch (ignoredLock) {}

    var groups = {};
    for (var g = job.groups.length - 1; g >= 0; g--) {
        var set = doc.layerSets.add();
        set.name = job.groups[g];
        groups[job.groups[g]] = set;
    }
    for (var i = job.layers.length - 1; i >= 0; i--) {
        var item = job.layers[i];
        if (!groups[item.group]) throw new Error('Unknown group for layer ' + item.name + ': ' + item.group);
        var file = new File(item.file);
        if (!file.exists) throw new Error('Missing layer asset: ' + item.file);
        var opened = app.open(file);
        if (Math.round(opened.width.as('px')) !== width || Math.round(opened.height.as('px')) !== height) {
            opened.close(SaveOptions.DONOTSAVECHANGES);
            throw new Error('Layer asset canvas mismatch: ' + item.file);
        }
        var duplicated = opened.activeLayer.duplicate(doc, ElementPlacement.PLACEATBEGINNING);
        opened.close(SaveOptions.DONOTSAVECHANGES);
        app.activeDocument = doc;
        duplicated.name = item.name;
        duplicated.visible = item.visible !== false;
        duplicated.move(groups[item.group], ElementPlacement.INSIDE);
    }

    var outputFile = new File(job.output_document);
    if (outputFile.exists) throw new Error('Refusing to overwrite output: ' + outputFile.fsName);
    if (job.output_document.toLowerCase().slice(-4) === '.psb') {
        var desc = new ActionDescriptor();
        desc.putObject(stringIDToTypeID('as'), stringIDToTypeID('largeDocumentFormat'), new ActionDescriptor());
        desc.putPath(stringIDToTypeID('in'), outputFile);
        desc.putBoolean(stringIDToTypeID('copy'), false);
        desc.putBoolean(stringIDToTypeID('lowerCase'), true);
        executeAction(stringIDToTypeID('save'), desc, DialogModes.NO);
    } else {
        var options = new PhotoshopSaveOptions();
        options.layers = true;
        options.embedColorProfile = true;
        doc.saveAs(outputFile, options, false, Extension.LOWERCASE);
    }
    if (!doc.saved || app.activeDocument !== doc || app.documents.length !== 1 ||
        doc.fullName.fsName.toLowerCase() !== job.output_document.toLowerCase()) {
        throw new Error('Unconfirmed save; do not close or replay.');
    }
    doc.close(SaveOptions.DONOTSAVECHANGES);
    var reopened = app.open(outputFile);
    if (Math.round(reopened.width.as('px')) !== width || Math.round(reopened.height.as('px')) !== height) {
        throw new Error('Canvas changed after reopen.');
    }
    var found = 0;
    for (var j = 0; j < job.layers.length; j++) {
        var expected = job.layers[j];
        var layer = reopened.layerSets.getByName(expected.group).artLayers.getByName(expected.name);
        if (layer.visible !== (expected.visible !== false)) throw new Error('Visibility mismatch: ' + expected.name);
        found++;
    }
    var reopenedReference = reopened.artLayers.getByName(job.reference_layer_name || '原图参考_锁定');
    if (reopenedReference.visible !== (job.reference_visible === true)) throw new Error('Reference visibility mismatch.');
    if (!reopened.saved || reopened.fullName.fsName.toLowerCase() !== job.output_document.toLowerCase()) throw new Error('Wrong or unsaved reopened document');
    return ['status=success','version=' + app.version,'path=' + reopened.fullName.fsName,'width=' + width,'height=' + height,'layers=' + found,'groups=' + job.groups.length,'saved=' + reopened.saved].join('|');
}());
"@

$photoshop = & $SubmitToGuard $source.FullName $output $jsx
$result = [string]$photoshop.Result
if (-not (Test-Path -LiteralPath $output -PathType Leaf)) { throw "Photoshop returned but output is missing: $output" }
if ($result -notmatch '^status=success\|' -or $result -notmatch '\|saved=true$') {throw 'Missing successful saved/reopen result'}
$sourceHashAfter = (Get-FileHash -LiteralPath $source.FullName -Algorithm SHA256).Hash
if ((Get-FileHash -LiteralPath $jobFile.FullName).Hash -ne $jobSha) {throw 'PS unknown: job changed during assembly'}
if ($inventoryHash -and (Get-FileHash -LiteralPath $job.asset_receipt).Hash -ne $inventoryHash) {
    throw 'PS unknown: restore receipt changed during assembly; no retry'
}
foreach ($layer in $job.layers) {
    if ((Get-FileHash -LiteralPath $layer.file).Hash -ne $boundAssets[[string]$layer.name]) {
        throw 'PS unknown: asset changed during assembly; no retry'
    }
}
$receipt = [ordered]@{
    schema = 'photoshop_assembly_receipt_v2'
    status = if ($sourceHashBefore -eq $sourceHashAfter) { 'success' } else { 'failed' }
    source = $source.FullName
    source_sha256_before = $sourceHashBefore
    source_sha256_after = $sourceHashAfter
    source_unchanged = $sourceHashBefore -eq $sourceHashAfter
    output = $output
    reopened_saved = $true
    assets = $boundAssets
    job_sha256 = $jobSha
    inventory_sha256 = $inventoryHash
    output_sha256 = (Get-FileHash -LiteralPath $output -Algorithm SHA256).Hash
    output_bytes = (Get-Item -LiteralPath $output).Length
    layer_count = $expectedCount
    photoshop_pid = $photoshop.Id
    photoshop_window = $null
    photoshop_result = $result
    completed_at = (Get-Date).ToString('o')
}
$encoded = [Text.Encoding]::UTF8.GetBytes(($receipt | ConvertTo-Json -Depth 5))
$stream = [IO.File]::Open($receiptPath, 'CreateNew', 'Write', 'None')
try { $stream.Write($encoded, 0, $encoded.Length) } finally { $stream.Dispose() }
$receipt | ConvertTo-Json -Depth 5
if (-not $receipt.source_unchanged) { throw 'Source file hash changed unexpectedly.' }
