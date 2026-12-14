#Requires -Version 7.0
[CmdletBinding()]
param(
    [string]$OutputPath,
    [switch]$FromWorkingTree
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
# 中文 Windows 终端默认可能是 GBK(936)，不切 UTF-8 会导致 git 输出的中文路径乱码并在 Test-Path 时静默丢失。
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$OutputEncoding = [System.Text.Encoding]::UTF8

Add-Type -AssemblyName System.IO.Compression
Add-Type -AssemblyName System.IO.Compression.FileSystem

$ProjectRoot = Split-Path -Parent $PSScriptRoot
$ProjectName = Split-Path -Leaf $ProjectRoot
if (-not $OutputPath) {
    $OutputPath = Join-Path (Split-Path -Parent $ProjectRoot) "$ProjectName.zip"
}
$OutputPath = [System.IO.Path]::GetFullPath($OutputPath)

$ExcludedDirectories = @(
    '.git',
    '.venv',
    'node_modules',
    'dist',
    '__pycache__',
    '.pytest_cache',
    '.ruff_cache',
    'uploads',
    'unpackage'
)
$ExcludedFiles = @('.env')

# 例外：目录被整体排除，但这个占位文件必须发出去，否则学生拿到包没有 uploads 目录，
# 上传功能第一步就报目录不存在。路径相对项目根，斜杠分隔。
$KeptDespiteExclusion = @(
    'apps/server/uploads/.gitkeep'
)

function Test-ExcludedPath {
    param([string]$RelativePath)

    $normalized = $RelativePath.Replace('\', '/')
    if ($KeptDespiteExclusion -contains $normalized) { return $false }

    $segments = $normalized -split '/'
    foreach ($segment in $segments) {
        if ($ExcludedDirectories -contains $segment) { return $true }
    }
    $fileName = $segments[-1]
    return $ExcludedFiles -contains $fileName
}

function Test-GitArchiveAvailable {
    $null = & git -C $ProjectRoot rev-parse --is-inside-work-tree 2>$null
    if ($LASTEXITCODE -ne 0) { return $false }

    $gitRoot = (& git -C $ProjectRoot rev-parse --show-toplevel).Trim()
    $relative = [System.IO.Path]::GetRelativePath($gitRoot, $ProjectRoot).Replace('\', '/')
    $headEntries = & git -C $gitRoot ls-tree --name-only HEAD -- $relative 2>$null
    if (-not $headEntries) { return $false }

    $status = & git -C $ProjectRoot status --porcelain -- . 2>$null
    return [string]::IsNullOrWhiteSpace(($status -join "`n"))
}

function New-ZipFromGitArchive {
    $gitRoot = (& git -C $ProjectRoot rev-parse --show-toplevel).Trim()
    $relative = [System.IO.Path]::GetRelativePath($gitRoot, $ProjectRoot).Replace('\', '/')
    & git -C $gitRoot archive --format=zip --output=$OutputPath HEAD -- $relative
    if ($LASTEXITCODE -ne 0) {
        throw "git archive 失败，未生成 $OutputPath"
    }
}

function New-ZipFromWorkingTree {
    $listed = & git -C $ProjectRoot ls-files --cached --others --exclude-standard -z -- .
    if ($LASTEXITCODE -ne 0) {
        throw 'git ls-files 失败。请在 Git 工作区中运行，或先用 git 初始化项目。'
    }

    $files = (($listed -join '') -split "`0") |
        Where-Object { $_ -and -not (Test-ExcludedPath $_) }

    $archive = [System.IO.Compression.ZipFile]::Open($OutputPath, [System.IO.Compression.ZipArchiveMode]::Create)
    try {
        foreach ($relative in $files) {
            $fullPath = Join-Path $ProjectRoot $relative
            if (-not (Test-Path -LiteralPath $fullPath -PathType Leaf)) { continue }
            if ([string]::Equals([System.IO.Path]::GetFullPath($fullPath), $OutputPath, [System.StringComparison]::OrdinalIgnoreCase)) {
                continue
            }
            $entryName = "$ProjectName/$($relative.Replace('\', '/'))"
            $null = [System.IO.Compression.ZipFileExtensions]::CreateEntryFromFile(
                $archive,
                $fullPath,
                $entryName,
                [System.IO.Compression.CompressionLevel]::Optimal
            )
        }
    }
    finally {
        $archive.Dispose()
    }
}

function Assert-ZipClean {
    $archive = [System.IO.Compression.ZipFile]::OpenRead($OutputPath)
    try {
        $leaked = foreach ($entry in $archive.Entries) {
            $relative = ($entry.FullName -split '/', 2)[-1]
            if ($KeptDespiteExclusion -contains $relative) { continue }
            $segments = $entry.FullName -split '/'
            $hasExcludedDirectory = @($segments | Where-Object { $ExcludedDirectories -contains $_ }).Count -gt 0
            $hasExcludedFile = $ExcludedFiles -contains $segments[-1]
            if ($hasExcludedDirectory -or $hasExcludedFile) { $entry.FullName }
        }
        $leaked = @($leaked)
        if ($leaked.Count -gt 0) {
            throw "打包结果包含应排除的路径：`n$($leaked -join "`n")"
        }

        $entrySet = [System.Collections.Generic.HashSet[string]]::new([System.StringComparer]::OrdinalIgnoreCase)
        foreach ($entry in $archive.Entries) {
            $rel = ($entry.FullName -split '/', 2)[-1]
            $null = $entrySet.Add($rel)
        }
        $requiredEntries = @(
            'README.md',
            'apps/server/uploads/.gitkeep',
            'data/scenic_spots.csv',
            'data/guide_texts.csv',
            'docs/01-任务与接口速查.md',
            'docs/02-开发实战指南.md',
            'docs/03-排错与自测.md',
            'docs/04-交付手册.md',
            'docs/附件/.gitkeep',
            'labs/run.py'
        )
        $missingRequired = @($requiredEntries | Where-Object { -not $entrySet.Contains($_) })
        if ($missingRequired.Count -gt 0) {
            throw "打包结果缺少必需文件（可能是路径编码异常）：`n$($missingRequired -join "`n")"
        }

        Write-Output "校验通过：$OutputPath（$($archive.Entries.Count) 个文件）"
    }
    finally {
        $archive.Dispose()
    }
}

if (Test-Path -LiteralPath $OutputPath) {
    Remove-Item -LiteralPath $OutputPath -Force
}

$useArchive = -not $FromWorkingTree -and (Test-GitArchiveAvailable)
if ($useArchive) {
    New-ZipFromGitArchive
    Write-Output '来源：git archive（HEAD，已提交内容）'
}
else {
    if (-not $FromWorkingTree) {
        Write-Output '来源：工作树（HEAD 未包含该项目或存在未提交改动，自动改用显式排除）'
    }
    else {
        Write-Output '来源：工作树（显式排除运行产物）'
    }
    New-ZipFromWorkingTree
}

Assert-ZipClean
