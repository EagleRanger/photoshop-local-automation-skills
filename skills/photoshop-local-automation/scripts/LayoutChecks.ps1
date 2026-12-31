function Get-LayoutTextKey($layer, $useIds) {
    if ($useIds) { return "id:$($layer.layerId)" }
    # Keep group boundaries, including literal slashes inside layer names.
    return (ConvertTo-Json -InputObject $layer.path -Compress)
}

function Compare-LayoutText($reference, $current) {
    if ($null -eq $reference.texts -or $null -eq $current.texts) { throw 'Missing native text list.' }
    $diffs = [System.Collections.Generic.List[string]]::new()
    if ($reference.texts.Count -eq 0) { $diffs.Add('no-reference-text') }
    foreach ($field in 'path','width','height','dpi','saved') {
        if ($reference.$field -ne $current.$field) { $diffs.Add("document.$field") }
    }
    if ($reference.texts.Count -ne $current.texts.Count) { $diffs.Add('text-count') }

    # Snapshots from earlier versions have no layer IDs. Only unique paths are safe there.
    $useIds = @($reference.texts | Where-Object { $null -ne $_.layerId }).Count -gt 0
    $lookup = [Collections.Generic.Dictionary[string,object]]::new([StringComparer]::Ordinal)
    foreach ($layer in $current.texts) {
        $key = Get-LayoutTextKey $layer $useIds
        if ($lookup.ContainsKey($key)) { $diffs.Add("ambiguous current: $key"); continue }
        $lookup.Add($key, $layer)
    }
    $seen = [Collections.Generic.HashSet[string]]::new([StringComparer]::Ordinal)
    foreach ($original in $reference.texts) {
        $key = Get-LayoutTextKey $original $useIds
        $label = $original.path -join ' / '
        if ($useIds) { $label += " [$key]" }
        if (-not $seen.Add($key) -or ($useIds -and $null -eq $original.layerId)) {
            $diffs.Add("ambiguous reference: $label")
            continue
        }
        if (-not $lookup.ContainsKey($key)) { $diffs.Add("missing: $label"); continue }
        $actual = $lookup[$key]
        if (-not $original.font -or -not $original.kind -or -not $original.path) {
            $diffs.Add("incomplete reference: $label")
        }
        if ($useIds -and (Get-LayoutTextKey $original $false) -cne (Get-LayoutTextKey $actual $false)) {
            $diffs.Add("$label / path")
        }
        foreach ($field in 'contents','kind','font','autoLeading','tracking','horizontalScale','justification','visible',
                           'effectiveVisible','fauxBold','fauxItalic','verticalScale') {
            if ($original.PSObject.Properties[$field] -and
                (-not $actual.PSObject.Properties[$field] -or $original.$field -cne $actual.$field)) {
                $diffs.Add("$label / $field")
            }
        }
        foreach ($field in 'sizePt','leadingPt','firstLineIndentPt','spaceBeforePt','spaceAfterPt') {
            if (-not $original.PSObject.Properties[$field]) { continue }
            $expected = $original.$field
            $observed = $actual.$field
            if (-not $actual.PSObject.Properties[$field] -or
                ($null -eq $expected) -ne ($null -eq $observed) -or
                ($null -ne $expected -and (-not [double]::IsFinite([double]$expected) -or -not [double]::IsFinite([double]$observed))) -or
                [Math]::Abs([double]$expected - [double]$observed) -gt 0.01) {
                $diffs.Add("$label / $field")
            }
        }
        foreach ($field in 'position','bounds','box') {
            if ($original.PSObject.Properties[$field] -and !$actual.PSObject.Properties[$field]) {
                $diffs.Add("$label / $field")
                continue
            }
            $expected = $original.$field
            $observed = $actual.$field
            if ($null -eq $expected -and $null -eq $observed) { continue }
            if ($null -eq $expected -or $null -eq $observed -or $expected.Count -ne $observed.Count) {
                $diffs.Add("$label / $field length")
                continue
            }
            for ($i=0; $i -lt $expected.Count; $i++) {
                if ($null -eq $expected[$i] -or $null -eq $observed[$i] -or
                    -not [double]::IsFinite([double]$expected[$i]) -or -not [double]::IsFinite([double]$observed[$i]) -or
                    [Math]::Abs([double]$expected[$i] - [double]$observed[$i]) -gt 1) {
                    $diffs.Add("$label / $field[$i]")
                }
            }
        }
        if ((ConvertTo-Json -InputObject $original.noBreak -Compress -Depth 10) -cne
            (ConvertTo-Json -InputObject $actual.noBreak -Compress -Depth 10)) {
            $diffs.Add("$label / noBreak")
        }
    }
    return $diffs.ToArray()
}

function Get-LayoutReviewHints($snapshot) {
    foreach ($layer in $snapshot.texts) {
        if ($layer.kind -ne 'TextType.PARAGRAPHTEXT' -or -not $layer.visible -or
            $layer.effectiveVisible -eq $false) { continue }
        # Report literal breaks, not a predicted Photoshop wrap or an edit request.
        $pattern = '(\d+(?:[.,]\d+)*)[ \t　]*(?:\r\n?|\n)[ \t　]*(万元|亿元|元|公里|千米|个月|km|m²|m³|米|座|根|个)'
        foreach ($hit in [regex]::Matches($layer.contents, $pattern)) {
            [pscustomobject]@{
                reason = 'number_unit_hard_break'
                path = $layer.path
                layerId = $layer.layerId
                offset = $hit.Index
                number = $hit.Groups[1].Value
                unit = $hit.Groups[2].Value
            }
        }
    }
}

function Test-LayoutImageFit {
    # All bounds are left, top, right, bottom in the same coordinate space.
    # Use the uncropped placement rectangle, never the masked visible bounds.
    param(
        [Parameter(Mandatory)][double[]]$SourcePixels,
        [Parameter(Mandatory)][double[]]$Frame,
        [Parameter(Mandatory)][double[]]$Placement,
        [Parameter(Mandatory)][ValidateSet('exact','contain','cover')][string]$Mode,
        [string]$ExpectedSha256,
        [string]$SourcePath,
        [ValidateRange(0,100)][double]$TolerancePx=1
    )
    if ($SourcePixels.Count -ne 2 -or $Frame.Count -ne 4 -or $Placement.Count -ne 4) {
        throw 'Expected two pixel dimensions and two four-coordinate rectangles.'
    }
    foreach ($value in $SourcePixels + $Frame + $Placement) {
        if ([double]::IsNaN($value) -or [double]::IsInfinity($value)) { throw 'Invalid dimension.' }
    }
    $width = $Placement[2] - $Placement[0]
    $height = $Placement[3] - $Placement[1]
    $frameWidth = $Frame[2] - $Frame[0]
    $frameHeight = $Frame[3] - $Frame[1]
    if ($width -le 0 -or $height -le 0 -or $frameWidth -le 0 -or $frameHeight -le 0 -or
        $SourcePixels[0] -le 0 -or $SourcePixels[1] -le 0) { throw 'Non-positive rectangle or source dimensions.' }

    $issues = [Collections.Generic.List[string]]::new()
    $sourceStatus = 'unverified'
    if ($SourcePath -or $ExpectedSha256) {
        if ($ExpectedSha256 -notmatch '^[a-f0-9]{64}$' -or -not $SourcePath) {
            throw 'Source verification requires a file and a complete SHA-256.'
        }
        $actualHash = (Get-FileHash -LiteralPath $SourcePath -Algorithm SHA256 -ErrorAction Stop).Hash
        if ($actualHash -ne $ExpectedSha256) {
            $sourceStatus = 'mismatch'
            $issues.Add('source')
        } else { $sourceStatus = 'matched' }
    }
    $sx = $frameWidth / $SourcePixels[0]
    $sy = $frameHeight / $SourcePixels[1]
    $scale = if ($Mode -eq 'cover') { [Math]::Max($sx,$sy) } else { [Math]::Min($sx,$sy) }
    if ([Math]::Abs($width - $scale * $SourcePixels[0]) -gt $TolerancePx -or
        [Math]::Abs($height - $scale * $SourcePixels[1]) -gt $TolerancePx) {
        $issues.Add('scale-or-aspect')
    }
    $edges = @(($Placement[0] - $Frame[0]), ($Placement[1] - $Frame[1]),
               ($Frame[2] - $Placement[2]), ($Frame[3] - $Placement[3]))
    if ($Mode -ne 'contain' -and ($edges -gt $TolerancePx).Count) { $issues.Add('gap') }
    if ($Mode -ne 'cover' -and ($edges -lt (-$TolerancePx)).Count) { $issues.Add('crop') }
    [pscustomobject]@{
        mode = $Mode
        source = $sourceStatus
        issues = $issues.ToArray()
        edgeInsetsPx = $edges
    }
}
