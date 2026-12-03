# Claude Wrapped for Windows, straight from PowerShell:
#
#   irm https://wrapped.zachnguyen.com/run.ps1 | iex
#
# Fetches the code into a temporary folder, runs it, and deletes the folder.
# To use options, for example --demo:
#
#   & ([scriptblock]::Create((irm https://wrapped.zachnguyen.com/run.ps1))) --demo
#
#   --install    keep it, as a "claude-wrapped" command in ~\.local\bin
#   --uninstall  remove that command again
#
# Everything is inside a block, so a download that gets cut off halfway runs
# nothing. It never uses "exit", which would close the window.

& {
    $ErrorActionPreference = 'Stop'
    $ProgressPreference = 'SilentlyContinue'
    $url = 'https://wrapped.zachnguyen.com/claude-wrapped.tar.gz'
    if ($env:CLAUDE_WRAPPED_URL) { $url = $env:CLAUDE_WRAPPED_URL }

    function Write-Message($text) {
        [Console]::Error.WriteLine("claude-wrapped: $text")
        $global:LASTEXITCODE = 1
    }

    # Windows has a fake "python" that only advertises the real one, so see
    # whether it works.
    function Find-Python {
        $ErrorActionPreference = 'Continue'
        $code = 'import sys; sys.exit(sys.version_info < (3, 9))'
        foreach ($name in 'python', 'python3', 'py') {
            $command = Get-Command $name -CommandType Application -ErrorAction SilentlyContinue |
                Select-Object -First 1
            if (-not $command) { continue }
            try {
                & $command.Source -c $code *> $null
                if ($LASTEXITCODE -eq 0) { return $command.Source }
            } catch { }
        }
    }

    $option = if ($args.Count) { "$($args[0])" } else { '' }

    if ($option -eq '--uninstall') {
        $cache = if ($env:XDG_CACHE_HOME) { $env:XDG_CACHE_HOME } else { Join-Path $env:USERPROFILE '.cache' }
        $paths = @(
            (Join-Path $cache 'claude-wrapped')
            (Join-Path $env:USERPROFILE '.local\share\claude-wrapped')
            (Join-Path $env:USERPROFILE '.local\bin\claude-wrapped.cmd')
        )
        foreach ($path in $paths) {
            if (Test-Path -LiteralPath $path) { Remove-Item -LiteralPath $path -Recurse -Force }
        }
        [Console]::Error.WriteLine('claude-wrapped: removed.')
        $global:LASTEXITCODE = 0
        return
    }

    $python = Find-Python
    if (-not $python) {
        Write-Message 'needs Python 3.9 or newer. Get it from https://www.python.org/downloads/'
        return
    }

    $folder = Join-Path ([IO.Path]::GetTempPath()) "claude-wrapped-$([Guid]::NewGuid().ToString('N'))"
    New-Item -ItemType Directory -Path $folder | Out-Null

    try {
        $archive = Join-Path $folder 'src.tar.gz'

        # Older versions of Windows don't try this by themselves.
        [Net.ServicePointManager]::SecurityProtocol =
            [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12

        try {
            Invoke-WebRequest -Uri $url -OutFile $archive -UseBasicParsing
        } catch {
            Write-Message "couldn't download $url"
            return
        }

        # Not with Python, because Windows hides what some Pythons put here.
        & (Join-Path $env:SystemRoot 'System32\tar.exe') -xzf $archive -C $folder
        $source = Join-Path $folder 'claude-wrapped'
        if ($LASTEXITCODE -ne 0 -or -not (Test-Path -LiteralPath (Join-Path $source 'claude_wrapped\cli.py'))) {
            Write-Message 'the download was damaged. Try again.'
            return
        }

        if ($option -eq '--install') {
            & $python -B (Join-Path $source 'claude_wrapped\windows_install.py')
            return
        }

        # --no-cache because a one-off run shouldn't leave anything behind.
        $launcher = Join-Path $source 'launch.py'
        Set-Content -LiteralPath $launcher -Encoding ASCII -Value @(
            'import sys'
            'from claude_wrapped.cli import main'
            'sys.exit(main())'
        )
        & $python -B $launcher --no-cache @args
    } finally {
        Remove-Item -LiteralPath $folder -Recurse -Force -ErrorAction SilentlyContinue
    }
} @args
