param(
    [Parameter(Mandatory = $true)][string]$InputPptx,
    [Parameter(Mandatory = $true)][string]$OutputPptx,
    [Parameter(Mandatory = $true)][string]$PreviewDir,
    [int]$VideoSlide = 0,
    [string]$VideoPlaceholderName = '视频占位图',
    [string]$VideoPath = '',
    [string]$PosterPath = '',
    [int]$ExpectedSlides = 0,
    [string[]]$GifCheckShapes = @(),
    [int]$MinVideoMs = 1000,
    [switch]$RequireNotes,
    [int]$Width = 1920,
    [int]$Height = 1080
)

$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.Encoding]::UTF8

if (!(Test-Path -LiteralPath $InputPptx -PathType Leaf)) { throw "Missing InputPptx: $InputPptx" }
$outParent = Split-Path -Parent $OutputPptx
if ($outParent) { New-Item -ItemType Directory -Path $outParent -Force | Out-Null }
New-Item -ItemType Directory -Path $PreviewDir -Force | Out-Null

$pp = New-Object -ComObject PowerPoint.Application
$deck = $pp.Presentations.Open($InputPptx, -1, 0, 0)
try {
    if ($ExpectedSlides -gt 0 -and $deck.Slides.Count -ne $ExpectedSlides) {
        throw "Expected $ExpectedSlides slides, got $($deck.Slides.Count)"
    }
    if ($VideoSlide -gt 0 -and $VideoPath) {
        if (!(Test-Path -LiteralPath $VideoPath -PathType Leaf)) { throw "Missing VideoPath: $VideoPath" }
        $s = $deck.Slides.Item($VideoSlide)
        $ph = $s.Shapes.Item($VideoPlaceholderName)
        $left = $ph.Left; $top = $ph.Top; $w = $ph.Width; $h = $ph.Height
        $clip = $s.Shapes.AddMediaObject2($VideoPath, 0, -1, $left, $top, $w, $h)
        $clip.Name = '演示视频'
        if ($PosterPath -and (Test-Path -LiteralPath $PosterPath -PathType Leaf)) {
            try { $clip.MediaFormat.SetDisplayPictureFromFile($PosterPath) } catch { Write-Output "Poster warning: $($_.Exception.Message)" }
        }
        $clip.AnimationSettings.PlaySettings.PlayOnEntry = 0
        $clip.AnimationSettings.PlaySettings.HideWhileNotPlaying = 0
        $ph.Delete()
    }
    $deck.SaveAs($OutputPptx, 24)
} finally {
    $deck.Close()
}

# Re-open read-only to verify structure, media, and speaker notes, then export PNG previews
$verify = $pp.Presentations.Open($OutputPptx, -1, 0, 0)
try {
    $slideCount = $verify.Slides.Count
    if ($ExpectedSlides -gt 0 -and $slideCount -ne $ExpectedSlides) {
        throw "Verify slide count mismatch: $slideCount"
    }
    foreach ($spec in $GifCheckShapes) {
        # Format: "2:三条数据外发路径"
        $parts = $spec -split ':', 2
        $sIdx = [int]$parts[0]
        $sName = $parts[1]
        $sh = $verify.Slides.Item($sIdx).Shapes.Item($sName)
        if ($sh.Type -ne 13) { throw "Slide $sIdx shape '$sName' expected picture Type=13, got $($sh.Type)" }
    }
    $videoMs = 0
    if ($VideoSlide -gt 0 -and $VideoPath) {
        $clipV = $verify.Slides.Item($VideoSlide).Shapes.Item('演示视频')
        $videoMs = $clipV.MediaFormat.Length
        if ($clipV.Type -ne 16 -or $videoMs -lt $MinVideoMs) {
            throw "Slide $VideoSlide video invalid: type=$($clipV.Type) len=$videoMs"
        }
    }
    for ($i = 1; $i -le $slideCount; $i++) {
        $s = $verify.Slides.Item($i)
        if ($RequireNotes) {
            $notePh = $s.NotesPage.Shapes.Placeholders | Where-Object { $_.PlaceholderFormat.Type -eq 2 } | Select-Object -First 1
            if ($null -eq $notePh -or [string]::IsNullOrWhiteSpace($notePh.TextFrame.TextRange.Text)) {
                throw "Slide $i missing speaker notes"
            }
        }
        $s.Export((Join-Path $PreviewDir ("slide-" + $i + ".png")), 'PNG', $Width, $Height)
    }
    Write-Output "FINALIZE_OK PowerPoint=$($pp.Version) Slides=$slideCount VideoMs=$videoMs Out=$OutputPptx"
} finally {
    $verify.Close()
}
