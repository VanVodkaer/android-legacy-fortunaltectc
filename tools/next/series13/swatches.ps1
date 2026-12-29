param(
    [Parameter(Mandatory)][string] $Card64,
    [Parameter(Mandatory)][string] $Card32,
    [switch] $Natural
)
$ErrorActionPreference="Stop"
Add-Type -AssemblyName System.Drawing
function Get-CTCColorFields {
    param([int]$Bits,[string]$File,[string[]]$Colors)
    $bitmap=[System.Drawing.Bitmap]::FromFile((Resolve-Path -LiteralPath $File).Path)
    try {
        if ($bitmap.Width -ne 544 -or $bitmap.Height -ne 960) {throw "Frame format"}
        for ($i=0;$i -lt 3;$i++) {
            $top=154+245*$i
            $observed=$bitmap.GetPixel(90,$top).ToArgb()
            $hex=$observed.ToString("X8").Substring(2)
            $diff=0
            for ($y=$top; $y -lt ($top+60); $y++) {
                for ($x=90; $x -lt 150; $x++) {
                    if ($bitmap.GetPixel($x,$y).ToArgb() -ne $observed) {$diff++}
                }
            }
            if ($diff -ne 0 -or ($Natural -and $hex -ne $Colors[$i])) {throw "Color field $Bits/$i outside reference"}
            [PSCustomObject]@{bits=$Bits;index=$i+1;left=90;top=$top;width=60;height=60;pixels=3600;different=$diff;expected=$Colors[$i];observed=$hex;exact=($Colors[$i] -eq $hex)}
        }
    } finally {$bitmap.Dispose()}
}
$all=@(Get-CTCColorFields 64 $Card64 @('1B5F69','167268','35834B')
       Get-CTCColorFields 32 $Card32 @('24456F','594995','964E6F'))
[PSCustomObject]@{pixels=($all|Measure-Object -Property pixels -Sum).Sum;exact_fields=($all|Where-Object exact|Measure-Object).Count;fields=$all} |ConvertTo-Json -Depth 4

