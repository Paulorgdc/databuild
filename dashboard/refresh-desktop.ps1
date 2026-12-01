param(
    [Parameter(Mandatory)][ValidateRange(1, 65535)][int]$Port,
    [string]$DesktopBin = "$env:ProgramFiles\Microsoft Power BI Desktop\bin"
)
# Full refresh of the local model through the Desktop's own Analysis Services (fallback for the Refresh button).
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
$client = [Reflection.Assembly]::LoadFrom((Join-Path $DesktopBin 'Microsoft.PowerBI.AdomdClient.dll'))
$type = $client.GetType('Microsoft.AnalysisServices.AdomdClient.AdomdConnection', $true)
$connection = [Activator]::CreateInstance($type, "Data Source=localhost:$Port")
$connection.Open()
try {
    $command = $connection.CreateCommand()
    $command.CommandText = 'SELECT [CATALOG_NAME] FROM $SYSTEM.DBSCHEMA_CATALOGS'
    $reader = $command.ExecuteReader(); [void]$reader.Read(); $database = $reader.GetString(0); $reader.Close()
    $command = $connection.CreateCommand()
    $command.CommandTimeout = 240
    $command.CommandText = '{"refresh":{"type":"full","objects":[{"database":"' + $database + '"}]}}'
    [void]$command.ExecuteNonQuery()
    'refresh completed'
} catch {
    $message = $_.Exception.InnerException.Message
    if (-not $message) { $message = $_.Exception.Message }
    'refresh failed: ' + $message.Substring(0, [Math]::Min(500, $message.Length))
    exit 1
} finally { $connection.Dispose() }
