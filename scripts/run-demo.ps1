$ErrorActionPreference = 'Stop'
$projectRoot = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$originalOutputEncoding = [Console]::OutputEncoding
$originalPythonIoEncoding = $env:PYTHONIOENCODING
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
$env:PYTHONIOENCODING = 'utf-8'
Push-Location $projectRoot

try {
    $cases = @(
        @{
            Name = 'Through-via example'
            ExpectedExitCode = 0
            Arguments = @(
                'file', '--snapshot', 'examples/through-via.json',
                '--positive-start', 'J1.1', '--positive-end', 'U1.1',
                '--negative-start', 'J1.2', '--negative-end', 'U1.2',
                '--threshold-mm', '0.25'
            )
        },
        @{
            Name = 'Threshold-gap example'
            ExpectedExitCode = 0
            Arguments = @(
                'file', '--snapshot', 'examples/threshold-gap.json',
                '--positive-start', 'J1.1', '--positive-end', 'U1.1',
                '--negative-start', 'J1.2', '--negative-end', 'U1.2',
                '--threshold-mm', '0.25'
            )
        },
        @{
            Name = 'Broken-route example (exit code 2 expected)'
            ExpectedExitCode = 2
            Arguments = @(
                'file', '--snapshot', 'examples/broken-via.json',
                '--positive-start', 'J1.1', '--positive-end', 'U1.1',
                '--negative-start', 'J1.2', '--negative-end', 'U1.2',
                '--threshold-mm', '0.25'
            )
        },
        @{
            Name = 'KVM USB debug A orientation'
            ExpectedExitCode = 0
            Arguments = @(
                'file', '--snapshot', 'testdata/kvm-usb-debug-a-snapshot.json',
                '--positive-start', 'J6.A6', '--positive-end', 'U5.5',
                '--negative-start', 'J6.A7', '--negative-end', 'U5.6',
                '--threshold-mm', '0.4', '--sample-step-mm', '0.2'
            )
        },
        @{
            Name = 'KVM USB debug B orientation'
            ExpectedExitCode = 0
            Arguments = @(
                'file', '--snapshot', 'testdata/kvm-usb-debug-b-snapshot.json',
                '--positive-start', 'J6.B6', '--positive-end', 'U5.5',
                '--negative-start', 'J6.B7', '--negative-end', 'U5.6',
                '--threshold-mm', '0.4', '--sample-step-mm', '0.2'
            )
        }
    )

    foreach ($case in $cases) {
        Write-Host "`n=== $($case.Name) ==="
        $arguments = $case.Arguments
        & py -3 -m lceda_diffpair_audit @arguments
        $actualExitCode = $LASTEXITCODE

        if ($actualExitCode -ne $case.ExpectedExitCode) {
            throw "Expected exit code $($case.ExpectedExitCode), received $actualExitCode."
        }

        Write-Host "Verified expected exit code $actualExitCode."
    }

    Write-Host "`nAll demonstration cases completed."
}
finally {
    Pop-Location
    [Console]::OutputEncoding = $originalOutputEncoding
    if ($null -eq $originalPythonIoEncoding) {
        Remove-Item Env:PYTHONIOENCODING -ErrorAction SilentlyContinue
    }
    else {
        $env:PYTHONIOENCODING = $originalPythonIoEncoding
    }
}
