$ErrorActionPreference = 'Stop'

$source = Join-Path $PSScriptRoot 'VLC'
$destination = Join-Path $PSScriptRoot 'VLC-lite'

if (-not (Test-Path (Join-Path $source 'libvlc.dll'))) {
    throw "VLC source folder was not found: $source"
}

$transformPlugin = Join-Path $source 'plugins/video_filter/libtransform_plugin.dll'
if (-not (Test-Path -LiteralPath $transformPlugin -PathType Leaf)) {
    throw "VLC video transform plugin was not found: $transformPlugin"
}

$rootFiles = @(
    'libvlc.dll',
    'libvlccore.dll',
    'vlc-cache-gen.exe',
    'AUTHORS.txt',
    'COPYING.txt',
    'NEWS.txt',
    'README.txt',
    'THANKS.txt'
)

$pluginCategories = @(
    'access',
    'codec',
    'd3d11',
    'd3d9',
    'demux',
    'packetizer',
    'video_chroma',
    'video_output'
)

$excludedPlugins = @(
    'access\libaccess_mms_plugin.dll',
    'access\libaccess_srt_plugin.dll',
    'access\libaccess_wasapi_plugin.dll',
    'access\libbluray-awt-j2se-1.4.1.jar',
    'access\libbluray-j2se-1.4.1.jar',
    'access\libcdda_plugin.dll',
    'access\libdcp_plugin.dll',
    'access\libdshow_plugin.dll',
    'access\libdtv_plugin.dll',
    'access\libdvdnav_plugin.dll',
    'access\libdvdread_plugin.dll',
    'access\libftp_plugin.dll',
    'access\libhttp_plugin.dll',
    'access\libhttps_plugin.dll',
    'access\liblibbluray_plugin.dll',
    'access\liblive555_plugin.dll',
    'access\librist_plugin.dll',
    'access\librtp_plugin.dll',
    'access\libsatip_plugin.dll',
    'access\libscreen_plugin.dll',
    'access\libsdp_plugin.dll',
    'access\libsftp_plugin.dll',
    'access\libtcp_plugin.dll',
    'access\libudp_plugin.dll',
    'access\libvcd_plugin.dll',
    'access\libvnc_plugin.dll',
    'codec\libx264_plugin.dll',
    'codec\libx26410b_plugin.dll',
    'codec\libx265_plugin.dll',
    'demux\libadaptive_plugin.dll'
)

if (Test-Path $destination) {
    Remove-Item -LiteralPath $destination -Recurse -Force
}

New-Item -ItemType Directory -Path $destination | Out-Null

foreach ($file in $rootFiles) {
    Copy-Item -LiteralPath (Join-Path $source $file) -Destination $destination
}

foreach ($category in $pluginCategories) {
    $targetDirectory = Join-Path $destination (Join-Path 'plugins' $category)
    New-Item -ItemType Directory -Path $targetDirectory -Force | Out-Null
    Get-ChildItem -LiteralPath (Join-Path (Join-Path $source 'plugins') $category) -File |
        Where-Object { "$category\$($_.Name)" -notin $excludedPlugins } |
        Copy-Item -Destination $targetDirectory
}

# Preserve video orientation in thumbnails.
$filterDirectory = Join-Path $destination 'plugins/video_filter'
New-Item -ItemType Directory -Path $filterDirectory -Force | Out-Null
Copy-Item -LiteralPath $transformPlugin -Destination $filterDirectory

& (Join-Path $destination 'vlc-cache-gen.exe') (Join-Path $destination 'plugins')
if ($LASTEXITCODE -ne 0) {
    throw 'Failed to generate VLC plugin cache.'
}

$mebibyte = 1024 * 1024
$sourceBytes = (Get-ChildItem $source -Recurse -File | Measure-Object Length -Sum).Sum
$liteBytes = (Get-ChildItem $destination -Recurse -File | Measure-Object Length -Sum).Sum
Write-Host ("Created VLC-lite: {0:N1} MiB (source: {1:N1} MiB, reduction: {2:N1}%)" -f ($liteBytes / $mebibyte), ($sourceBytes / $mebibyte), (100 * (1 - $liteBytes / $sourceBytes)))
